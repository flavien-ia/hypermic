// HyperMic pour macOS : l'exécutable de l'application HyperMic.app.
//
// Un seul binaire, plusieurs rôles selon le premier argument :
//
//   (aucun)        lanceur : démarre le programme Python du projet et attend sa fin
//                  (c'est ce que lance le LaunchAgent ; les autorisations de macOS,
//                  micro, son système, pilotage des navigateurs, sont ainsi données
//                  à « HyperMic » et valent pour tout ce qu'il lance)
//   processus      liste en JSON les programmes qui utilisent le micro ou le son
//   capture        enregistre le micro et le son de l'ordinateur, à 16 kHz mono,
//                  sur la sortie standard, jusqu'à SIGTERM ou fermeture de l'entrée
//   alerte <json>  petite fenêtre en haut à droite, sans prendre le focus ;
//                  écrit sur la sortie le bouton choisi, ou « expire »
//
// Le chemin du projet est écrit dans Info.plist (clé RVProjet) par mac/installer.sh.
// macOS 14.2 au moins (capture du son système par Core Audio).

import AppKit
import AVFoundation
import CoreAudio
import Foundation

setvbuf(stdout, nil, _IONBF, 0)
signal(SIGPIPE, SIG_IGN)

func journal(_ texte: String) {
    FileHandle.standardError.write((texte + "\n").data(using: .utf8)!)
}

// MARK: - Core Audio, lecture de propriétés

func adresse(_ selecteur: AudioObjectPropertySelector,
             _ portee: AudioObjectPropertyScope = kAudioObjectPropertyScopeGlobal) -> AudioObjectPropertyAddress {
    AudioObjectPropertyAddress(mSelector: selecteur, mScope: portee, mElement: kAudioObjectPropertyElementMain)
}

func lireUInt32(_ objet: AudioObjectID, _ selecteur: AudioObjectPropertySelector) -> UInt32? {
    var a = adresse(selecteur)
    var valeur: UInt32 = 0
    var taille = UInt32(MemoryLayout<UInt32>.size)
    return AudioObjectGetPropertyData(objet, &a, 0, nil, &taille, &valeur) == noErr ? valeur : nil
}

func lireChaine(_ objet: AudioObjectID, _ selecteur: AudioObjectPropertySelector) -> String? {
    var a = adresse(selecteur)
    var valeur: Unmanaged<CFString>?
    var taille = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
    guard AudioObjectGetPropertyData(objet, &a, 0, nil, &taille, &valeur) == noErr, let v = valeur else { return nil }
    return v.takeRetainedValue() as String
}

func lireListe(_ objet: AudioObjectID, _ selecteur: AudioObjectPropertySelector) -> [AudioObjectID] {
    var a = adresse(selecteur)
    var taille: UInt32 = 0
    guard AudioObjectGetPropertyDataSize(objet, &a, 0, nil, &taille) == noErr, taille > 0 else { return [] }
    var liste = [AudioObjectID](repeating: 0, count: Int(taille) / MemoryLayout<AudioObjectID>.size)
    guard AudioObjectGetPropertyData(objet, &a, 0, nil, &taille, &liste) == noErr else { return [] }
    return liste
}

func peripheriqueParDefaut(_ selecteur: AudioObjectPropertySelector) -> AudioObjectID {
    lireUInt32(AudioObjectID(kAudioObjectSystemObject), selecteur).map { AudioObjectID($0) } ?? AudioObjectID(kAudioObjectUnknown)
}

func cheminDuProcessus(_ pid: pid_t) -> String {
    var tampon = [CChar](repeating: 0, count: 4096)
    let n = proc_pidpath(pid, &tampon, UInt32(tampon.count))
    return n > 0 ? String(cString: tampon) : ""
}

// MARK: - processus : qui tient le micro, qui joue du son

func listerProcessus() {
    var sortie: [[String: Any]] = []
    for objet in lireListe(AudioObjectID(kAudioObjectSystemObject), kAudioHardwarePropertyProcessObjectList) {
        guard let pid = lireUInt32(objet, kAudioProcessPropertyPID) else { continue }
        let entree = (lireUInt32(objet, kAudioProcessPropertyIsRunningInput) ?? 0) != 0
        let joue = (lireUInt32(objet, kAudioProcessPropertyIsRunningOutput) ?? 0) != 0
        if !entree && !joue { continue }
        sortie.append([
            "pid": Int(Int32(bitPattern: pid)),
            "bundle": lireChaine(objet, kAudioProcessPropertyBundleID) ?? "",
            "chemin": cheminDuProcessus(pid_t(Int32(bitPattern: pid))),
            "entree": entree,
            "sortie": joue,
        ])
    }
    let data = try! JSONSerialization.data(withJSONObject: sortie)
    FileHandle.standardOutput.write(data)
    exit(0)
}

// MARK: - capture

// Trame écrite sur la sortie : 1 octet (M micro, S son système), longueur en octets
// (UInt32 petit-boutiste), puis les échantillons Int16 à 16 kHz mono.
let fileEcriture = DispatchQueue(label: "ecriture")

func emettre(_ piste: UInt8, _ donnees: Data) {
    guard !donnees.isEmpty else { return }
    fileEcriture.async {
        var entete = Data([piste])
        var n = UInt32(donnees.count).littleEndian
        entete.append(Data(bytes: &n, count: 4))
        do {
            try FileHandle.standardOutput.write(contentsOf: entete + donnees)
        } catch {
            exit(0)  // Python a fermé la sortie : fin de l'enregistrement
        }
    }
}

final class Convertisseur {
    let format16k = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16000, channels: 1, interleaved: true)!
    let convertisseur: AVAudioConverter

    init?(depuis format: AVAudioFormat) {
        guard let c = AVAudioConverter(from: format, to: format16k) else { return nil }
        c.downmix = true
        convertisseur = c
    }

    func convertir(_ tampon: AVAudioPCMBuffer) -> Data {
        let capacite = AVAudioFrameCount(Double(tampon.frameLength) * 16000 / tampon.format.sampleRate) + 64
        guard let sortie = AVAudioPCMBuffer(pcmFormat: format16k, frameCapacity: capacite) else { return Data() }
        var fourni = false
        var erreur: NSError?
        convertisseur.convert(to: sortie, error: &erreur) { _, statut in
            if fourni {
                statut.pointee = .noDataNow
                return nil
            }
            fourni = true
            statut.pointee = .haveData
            return tampon
        }
        guard erreur == nil, let canal = sortie.int16ChannelData else { return Data() }
        return Data(bytes: canal[0], count: Int(sortie.frameLength) * 2)
    }
}

// Le micro par défaut, par AVAudioEngine. Changement de micro (AirPods) : l'engine
// signale un changement de configuration, on la relance sur le nouveau.
final class CaptureMicro {
    var engine = AVAudioEngine()
    var convertisseur: Convertisseur?

    func demarrer() {
        engine.stop()
        engine = AVAudioEngine()
        let entree = engine.inputNode
        let format = entree.outputFormat(forBus: 0)
        guard format.sampleRate > 0, let c = Convertisseur(depuis: format) else {
            journal("erreur: micro indisponible, nouvel essai dans 2 s")
            DispatchQueue.main.asyncAfter(deadline: .now() + 2) { self.demarrer() }
            return
        }
        convertisseur = c
        entree.installTap(onBus: 0, bufferSize: 4096, format: format) { [weak self] tampon, _ in
            guard let self, let c = self.convertisseur else { return }
            emettre(UInt8(ascii: "M"), c.convertir(tampon))
        }
        NotificationCenter.default.addObserver(forName: .AVAudioEngineConfigurationChange, object: engine, queue: .main) { [weak self] _ in
            journal("info: micro changé, bascule")
            self?.demarrer()
        }
        do {
            try engine.start()
            let id = peripheriqueParDefaut(kAudioHardwarePropertyDefaultInputDevice)
            journal("micro: \(lireChaine(id, kAudioObjectPropertyName) ?? "micro par défaut")")
        } catch {
            journal("erreur: démarrage du micro impossible (\(error.localizedDescription)), nouvel essai dans 2 s")
            DispatchQueue.main.asyncAfter(deadline: .now() + 2) { self.demarrer() }
        }
    }
}

// Le son de l'ordinateur (tout ce qui sort, sauf nous) par un « tap » Core Audio,
// branché sur un périphérique agrégé privé autour de la sortie par défaut.
// Changement de sortie (AirPods) : on reconstruit le tout sur la nouvelle.
final class CaptureSysteme {
    var tap = AudioObjectID(kAudioObjectUnknown)
    var agrege = AudioObjectID(kAudioObjectUnknown)
    var procID: AudioDeviceIOProcID?
    let file = DispatchQueue(label: "son-systeme")

    func demarrer() {
        arreter()
        let description = CATapDescription(stereoGlobalTapButExcludeProcesses: [])
        description.uuid = UUID()
        description.name = "HyperMic"
        description.isPrivate = true
        description.muteBehavior = .unmuted
        var st = AudioHardwareCreateProcessTap(description, &tap)
        guard st == noErr else {
            journal("erreur: capture du son système refusée (code \(st)) : autorisation « Enregistrement audio du système » à donner à HyperMic")
            return
        }
        var a = adresse(kAudioTapPropertyFormat)
        var asbd = AudioStreamBasicDescription()
        var taille = UInt32(MemoryLayout<AudioStreamBasicDescription>.size)
        st = AudioObjectGetPropertyData(tap, &a, 0, nil, &taille, &asbd)
        guard st == noErr, let format = AVAudioFormat(streamDescription: &asbd), let convertisseur = Convertisseur(depuis: format) else {
            journal("erreur: format du son système illisible (code \(st))")
            return
        }
        let sortie = peripheriqueParDefaut(kAudioHardwarePropertyDefaultOutputDevice)
        guard let uidSortie = lireChaine(sortie, kAudioDevicePropertyDeviceUID) else {
            journal("erreur: sortie audio par défaut introuvable")
            return
        }
        let reglages: [String: Any] = [
            kAudioAggregateDeviceNameKey: "HyperMic",
            kAudioAggregateDeviceUIDKey: UUID().uuidString,
            kAudioAggregateDeviceMainSubDeviceKey: uidSortie,
            kAudioAggregateDeviceIsPrivateKey: true,
            kAudioAggregateDeviceIsStackedKey: false,
            kAudioAggregateDeviceTapAutoStartKey: true,
            kAudioAggregateDeviceSubDeviceListKey: [[kAudioSubDeviceUIDKey: uidSortie]],
            kAudioAggregateDeviceTapListKey: [[
                kAudioSubTapDriftCompensationKey: true,
                kAudioSubTapUIDKey: description.uuid.uuidString,
            ]],
        ]
        st = AudioHardwareCreateAggregateDevice(reglages as CFDictionary, &agrege)
        guard st == noErr else {
            journal("erreur: périphérique agrégé impossible (code \(st))")
            return
        }
        st = AudioDeviceCreateIOProcIDWithBlock(&procID, agrege, file) { _, donnees, _, _, _ in
            guard let tampon = AVAudioPCMBuffer(pcmFormat: format, bufferListNoCopy: donnees, deallocator: nil) else { return }
            emettre(UInt8(ascii: "S"), convertisseur.convertir(tampon))
        }
        guard st == noErr else {
            journal("erreur: lecture du son système impossible (code \(st))")
            return
        }
        st = AudioDeviceStart(agrege, procID)
        if st == noErr {
            journal("systeme: \(lireChaine(sortie, kAudioObjectPropertyName) ?? "sortie par défaut")")
        } else {
            journal("erreur: démarrage du son système impossible (code \(st))")
        }
    }

    func arreter() {
        if agrege != kAudioObjectUnknown {
            if let p = procID {
                AudioDeviceStop(agrege, p)
                AudioDeviceDestroyIOProcID(agrege, p)
            }
            AudioHardwareDestroyAggregateDevice(agrege)
        }
        if tap != kAudioObjectUnknown {
            AudioHardwareDestroyProcessTap(tap)
        }
        agrege = AudioObjectID(kAudioObjectUnknown)
        tap = AudioObjectID(kAudioObjectUnknown)
        procID = nil
    }
}

func capturer() -> Never {
    let micro = CaptureMicro()
    let systeme = CaptureSysteme()

    // L'arrêt se branche AVANT de démarrer : la création du tap peut attendre que
    // la personne réponde à la demande d'autorisation de macOS (vu sur le Mac de
    // GitHub, où personne ne répond), et l'arrêt doit rester propre pendant ce temps.
    func finir() -> Never {
        systeme.arreter()
        micro.engine.stop()
        fileEcriture.sync {}
        exit(0)
    }
    signal(SIGTERM, SIG_IGN)
    signal(SIGINT, SIG_IGN)
    var sources: [DispatchSourceSignal] = []
    for s in [SIGTERM, SIGINT] {
        let source = DispatchSource.makeSignalSource(signal: s, queue: .main)
        source.setEventHandler { finir() }
        source.resume()
        sources.append(source)
    }
    // Entrée standard fermée : le programme Python s'est arrêté, on s'arrête aussi.
    Thread.detachNewThread {
        while FileHandle.standardInput.availableData.count > 0 {}
        DispatchQueue.main.async { finir() }
    }

    // Démarrage sur la file principale, une fois l'arrêt en place ; le micro
    // d'abord, le son système ensuite (il peut attendre l'autorisation).
    DispatchQueue.main.async {
        micro.demarrer()
        DispatchQueue.global().async {
            systeme.demarrer()
            var a = adresse(kAudioHardwarePropertyDefaultOutputDevice)
            AudioObjectAddPropertyListenerBlock(AudioObjectID(kAudioObjectSystemObject), &a, systeme.file) { _, _ in
                journal("info: sortie audio changée, bascule")
                systeme.demarrer()
            }
        }
    }
    withExtendedLifetime(sources) { dispatchMain() }
}

// MARK: - alerte

final class Alerte: NSObject, NSApplicationDelegate {
    let titre: String
    let pastille: NSColor
    let lignes: [(String, Bool)]
    let boutons: [String]
    let duree: Double
    var panneau: NSPanel!

    init(_ r: [String: Any]) {
        titre = r["titre"] as? String ?? "HyperMic"
        pastille = (r["couleur"] as? String) == "orange" ? .systemOrange : .systemRed
        lignes = (r["lignes"] as? [[Any]] ?? []).map { ($0.first as? String ?? "", ($0.last as? String) == "citation") }
        boutons = r["boutons"] as? [String] ?? ["OK"]
        duree = r["duree"] as? Double ?? 15
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let pile = NSStackView()
        pile.orientation = .vertical
        pile.alignment = .leading
        pile.spacing = 6
        pile.edgeInsets = NSEdgeInsets(top: 14, left: 18, bottom: 14, right: 18)

        let point = NSTextField(labelWithString: "●")
        point.textColor = pastille
        let entete = NSTextField(labelWithString: titre)
        entete.font = .boldSystemFont(ofSize: 13)
        pile.addArrangedSubview(NSStackView(views: [point, entete]))
        for (texte, citation) in lignes {
            let l = NSTextField(wrappingLabelWithString: texte)
            l.font = citation ? NSFontManager.shared.convert(.systemFont(ofSize: 12), toHaveTrait: .italicFontMask) : .systemFont(ofSize: 12)
            l.textColor = citation ? .labelColor : .secondaryLabelColor
            l.preferredMaxLayoutWidth = 360
            pile.addArrangedSubview(l)
        }
        let rangee = NSStackView()
        for (i, libelle) in boutons.enumerated() {
            let b = NSButton(title: libelle, target: self, action: #selector(clic(_:)))
            b.tag = i
            b.bezelStyle = .rounded
            if i == boutons.count - 1 { b.keyEquivalent = "\r" }
            rangee.addArrangedSubview(b)
        }
        pile.addArrangedSubview(rangee)
        pile.setCustomSpacing(12, after: pile.arrangedSubviews[pile.arrangedSubviews.count - 2])

        panneau = NSPanel(contentRect: .zero, styleMask: [.nonactivatingPanel, .titled, .fullSizeContentView], backing: .buffered, defer: false)
        panneau.titleVisibility = .hidden
        panneau.titlebarAppearsTransparent = true
        panneau.isMovableByWindowBackground = true
        panneau.level = .statusBar
        panneau.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        panneau.hidesOnDeactivate = false
        panneau.contentView = pile
        panneau.setContentSize(pile.fittingSize)
        if let ecran = NSScreen.main?.visibleFrame {
            panneau.setFrameOrigin(NSPoint(x: ecran.maxX - panneau.frame.width - 12, y: ecran.maxY - panneau.frame.height - 12))
        }
        panneau.orderFrontRegardless()
        DispatchQueue.main.asyncAfter(deadline: .now() + duree) { self.repondre("expire") }
    }

    @objc func clic(_ bouton: NSButton) { repondre(boutons[bouton.tag]) }

    func repondre(_ reponse: String) {
        FileHandle.standardOutput.write((reponse + "\n").data(using: .utf8)!)
        exit(0)
    }
}

func alerter(_ json: String) -> Never {
    let r = (try? JSONSerialization.jsonObject(with: Data(json.utf8))) as? [String: Any] ?? [:]
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let delegue = Alerte(r)
    app.delegate = delegue
    withExtendedLifetime(delegue) { app.run() }
    exit(0)
}

// MARK: - lanceur

// essai : lance mac/essai_mac.py sous l'identité de l'application, sortie dans
// ~/.hypermic/essai.txt. À ouvrir par `open -W -n HyperMic.app --args essai …` :
// lancé depuis un terminal, l'essai demanderait les autorisations pour le terminal.
func lancer(essai: Bool = false) -> Never {
    guard let projet = Bundle.main.object(forInfoDictionaryKey: "RVProjet") as? String else {
        journal("RVProjet absent d'Info.plist : relancer mac/installer.sh")
        exit(1)
    }
    let p = Process()
    p.executableURL = URL(fileURLWithPath: projet + "/.venv/bin/python")
    if essai {
        p.arguments = [projet + "/mac/essai_mac.py"] + Array(CommandLine.arguments.dropFirst(2))
        let dossier = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".hypermic")
        try? FileManager.default.createDirectory(at: dossier, withIntermediateDirectories: true)
        let fichier = dossier.appendingPathComponent("essai.txt")
        FileManager.default.createFile(atPath: fichier.path, contents: nil)
        if let h = try? FileHandle(forWritingTo: fichier) {
            p.standardOutput = h
            p.standardError = h
        }
    } else {
        // Python dans ce processus : l'icône de la barre des menus est alors à HyperMic, et non
        // à « python3.x » (réglages Barre des menus de macOS). Repli sur un processus à part.
        lancerIntegre(projet: projet)
        p.arguments = [projet + "/hypermic.pyw"] + Array(CommandLine.arguments.dropFirst())
    }
    p.currentDirectoryURL = URL(fileURLWithPath: projet)
    var env = ProcessInfo.processInfo.environment
    env["HYPERMIC_HELPER"] = Bundle.main.executablePath
    p.environment = env
    signal(SIGTERM, SIG_IGN)
    let source = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
    source.setEventHandler { p.terminate() }
    source.resume()
    do {
        try p.run()
    } catch {
        journal("Lancement de Python impossible : \(error.localizedDescription)")
        exit(1)
    }
    DispatchQueue.global().async {
        p.waitUntilExit()
        exit(p.terminationStatus)
    }
    withExtendedLifetime(source) { dispatchMain() }
}

// MARK: - Python dans ce processus

// La bibliothèque de Python du venv : uv (python-build-standalone) la pose dans <base>/lib,
// python.org et Homebrew dans un framework. <base> vient de « home » dans .venv/pyvenv.cfg.
func bibliothequePython(projet: String) -> String? {
    guard let cfg = try? String(contentsOfFile: projet + "/.venv/pyvenv.cfg", encoding: .utf8) else { return nil }
    var home = "", version = ""
    for ligne in cfg.split(separator: "\n") {
        let morceaux = ligne.split(separator: "=", maxSplits: 1).map { $0.trimmingCharacters(in: .whitespaces) }
        guard morceaux.count == 2 else { continue }
        if morceaux[0] == "home" { home = morceaux[1] }
        if morceaux[0] == "version_info" || (morceaux[0] == "version" && version.isEmpty) { version = morceaux[1] }
    }
    let mm = version.split(separator: ".").prefix(2).joined(separator: ".")
    guard !home.isEmpty, !mm.isEmpty else { return nil }
    let base = (home as NSString).deletingLastPathComponent
    let candidats = [
        base + "/lib/libpython\(mm).dylib",
        base + "/Python",
        base + "/Frameworks/Python.framework/Versions/\(mm)/Python",
    ]
    return candidats.first { FileManager.default.fileExists(atPath: $0) }
}

// Lance hypermic.pyw dans ce processus et ne revient pas. Revient (pour le repli) si la
// bibliothèque est introuvable ou ne se charge pas. Le venv est trouvé par PYTHONEXECUTABLE
// et argv[0] (sys.executable reste .venv/bin/python, ce que le reste du programme attend).
// HYPERMIC_INTEGRE=0 force l'ancien lancement.
func lancerIntegre(projet: String) {
    if ProcessInfo.processInfo.environment["HYPERMIC_INTEGRE"] == "0" { return }
    guard let biblio = bibliothequePython(projet: projet) else {
        journal("Bibliothèque de Python introuvable : Python tourne à part")
        return
    }
    guard let h = dlopen(biblio, RTLD_NOW | RTLD_GLOBAL), let f = dlsym(h, "Py_BytesMain") else {
        journal("Bibliothèque de Python illisible (\(biblio)) : Python tourne à part")
        return
    }
    typealias PyBytesMain = @convention(c) (Int32, UnsafeMutablePointer<UnsafeMutablePointer<CChar>?>?) -> Int32
    let principal = unsafeBitCast(f, to: PyBytesMain.self)
    let python = projet + "/.venv/bin/python"
    setenv("PYTHONEXECUTABLE", python, 1)
    setenv("HYPERMIC_HELPER", Bundle.main.executablePath ?? "", 1)
    setenv("HYPERMIC_INTEGRE", "1", 1)
    FileManager.default.changeCurrentDirectoryPath(projet)
    let arguments = [python, projet + "/hypermic.pyw"] + Array(CommandLine.arguments.dropFirst())
    var argv: [UnsafeMutablePointer<CChar>?] = arguments.map { strdup($0) } + [nil]
    exit(principal(Int32(arguments.count), &argv))
}

// Essai du lancement intégré : un petit programme Python, dans ce processus, écrit ce qu'il voit.
func essaiIntegre(_ code: String) -> Never {
    guard let projet = Bundle.main.object(forInfoDictionaryKey: "RVProjet") as? String,
          let biblio = bibliothequePython(projet: projet),
          let h = dlopen(biblio, RTLD_NOW | RTLD_GLOBAL), let f = dlsym(h, "Py_BytesMain") else {
        print("bibliothèque de Python introuvable ou illisible")
        exit(1)
    }
    typealias PyBytesMain = @convention(c) (Int32, UnsafeMutablePointer<UnsafeMutablePointer<CChar>?>?) -> Int32
    let python = projet + "/.venv/bin/python"
    setenv("PYTHONEXECUTABLE", python, 1)
    FileManager.default.changeCurrentDirectoryPath(projet)
    let arguments = [python, "-c", code]
    var argv: [UnsafeMutablePointer<CChar>?] = arguments.map { strdup($0) } + [nil]
    exit(unsafeBitCast(f, to: PyBytesMain.self)(Int32(arguments.count), &argv))
}

// MARK: - aiguillage

let args = CommandLine.arguments
switch args.count > 1 ? args[1] : "" {
case "processus": listerProcessus()
case "capture": capturer()
case "alerte": alerter(args.count > 2 ? args[2] : "{}")
case "essai": lancer(essai: true)
case "essai-integre": essaiIntegre(args.count > 2 ? args[2] : "print('ok')")
case "": lancer()
default:
    if args[1].hasPrefix("-") { lancer() }  // options passées au programme Python (--veille)
    journal("rôle inconnu : \(args[1])")
    exit(2)
}

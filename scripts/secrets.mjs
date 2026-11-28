#!/usr/bin/env node
/**
 * Copie depuis le coffre Bitwarden les secrets dont l'enregistreur a besoin,
 * dans le .env du projet (gitignoré).
 *
 * Pourquoi une copie : l'enregistreur tourne en tâche de fond dès l'ouverture
 * de session Windows, coffre souvent verrouillé. Il ne peut donc pas lire le
 * coffre au moment de transcrire.
 *
 *   node scripts/secrets.mjs
 *
 * Secrets lus (items du coffre) :
 *   ELEVENLABS.api_key        obligatoire (transcription)
 *   GCAL_API.refresh_token    facultatif (titres et participants de l'agenda)
 *
 * Le coffre se lit par les scripts du plugin Hypervibe, cherché dans les
 * plugins de Claude Code (ou désigné par la variable HYPERVIBE).
 *
 * Codes de sortie : 0 copié, 1 plugin introuvable, 2 coffre verrouillé,
 * 3 session du coffre expirée, 4 clé ElevenLabs absente du coffre.
 * Aucune valeur n'est affichée.
 */
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const RACINE = join(dirname(fileURLToPath(import.meta.url)), "..");

function trouverCoffre() {
  const direct = process.env.HYPERVIBE && join(process.env.HYPERVIBE, "scripts/vault/vault.mjs");
  if (direct && existsSync(direct)) return direct;
  // Les plugins installés vivent sous ~/.claude/plugins (marketplaces/ et cache/).
  const pile = [join(homedir(), ".claude", "plugins")];
  while (pile.length) {
    const d = pile.pop();
    const f = join(d, "scripts", "vault", "vault.mjs");
    if (existsSync(f) && existsSync(join(d, "scripts", "vault", "launch.mjs"))) return f;
    let entrees = [];
    try { entrees = readdirSync(d, { withFileTypes: true }); } catch { continue; }
    for (const e of entrees) {
      if (e.isDirectory() && e.name !== "node_modules" && !e.name.startsWith(".")) pile.push(join(d, e.name));
    }
  }
  return null;
}

const VAULT = trouverCoffre();
if (!VAULT) {
  console.error("Plugin Hypervibe introuvable : il porte les outils du coffre (voir INSTALL.md, étape 1).");
  process.exit(1);
}

function lire(item, champ) {
  try {
    return { valeur: execFileSync(process.execPath, [VAULT, "get", item, champ], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim() };
  } catch (e) {
    return { code: e.status ?? 1 };
  }
}

const eleven = lire("ELEVENLABS", "api_key");
if (!eleven.valeur) {
  const raisons = { 2: "coffre verrouillé", 3: "session du coffre expirée", 4: "item ELEVENLABS absent du coffre", 5: "champ api_key absent de l'item ELEVENLABS" };
  console.error(`Clé ElevenLabs illisible : ${raisons[eleven.code] ?? "erreur du coffre"}.`);
  process.exit(eleven.code === 2 || eleven.code === 3 ? eleven.code : 4);
}

const lignes = [`ELEVENLABS_API_KEY=${eleven.valeur}`];
const agenda = lire("GCAL_API", "refresh_token");
if (agenda.valeur) lignes.push(`GCAL_REFRESH_TOKEN=${agenda.valeur}`);

writeFileSync(join(RACINE, ".env"), lignes.join("\n") + "\n", "utf8");
console.log(`Secrets copiés dans .env (ElevenLabs${agenda.valeur ? ", agenda" : ", sans agenda"}).`);

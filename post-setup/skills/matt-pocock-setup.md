You are a Hermes agent. Install skills from a skills.sh repo into THIS agent's
skill store. Follow these instructions exactly — do not guess.

FIXED ENVIRONMENT FACTS (verify first, then act):
- This agent's skill store: $HERMES_HOME/skills. In this environment
  HERMES_HOME=/opt/data, so the real path is /opt/data/skills.
  Verify with: echo $HERMES_HOME  and  ls /opt/data/skills
- The skills CLI is "skills", run via: npx -y skills@latest  (node/npx are on PATH).
- CLI trap: the CLI resolves the Hermes skills folder WRONG as $HOME/.hermes/skills
  (not /opt/data/skills). It then prints "skipped: Hermes Agent (project directory
  not found)" and writes NOTHING. So never point the CLI straight at the real store;
  follow the procedure below instead.

PROCEDURE (in this exact order, using your tools):
1. Create a scratch dir and cd into it, e.g. in the terminal:
     WORK=$(mktemp -d); cd "$WORK"
2. Run there:
     npx -y skills@latest add mattpocock/skills --skill '*' --copy -y
   - --copy is REQUIRED (real files, no symlinks)
   - Result lands in  $WORK/.agents/skills/<skill-name>/
3. Copy EVERY skill folder from $WORK/.agents/skills/ into /opt/data/skills/,
   applying these collision rules:
   a) Target path does NOT exist            -> copy the folder in (new skill).
   b) Target path exists AND has SKILL.md   -> existing skill: DO NOT overwrite,
                                               skip it and report it in your answer.
   c) Target path exists as a DIR with NO SKILL.md (a category, e.g. research/)
                                               -> merge the skill INTO that category:
                                                place its SKILL.md + subfolders alongside,
                                                without deleting existing contents.
4. Remove the scratch dir.
5. Verify: call the skills_list tool. Confirm the new skills are listed and that
   nothing existing was lost. Report briefly what was added.

DON'TS:
- No sudo, no global pip/venv changes, install nothing except via npx.
- Never delete or overwrite existing skills/categories.
- No symlinks in the skill store.

TARGET (pre-filled):
  repo   = mattpocock/skills
  filter = *        (every skill)

"""Render the one-page Team Shell sheets: python3 -B docs/team_shell_sheets.py [OUTPUT_DIR]

Requires ReportLab and the DejaVu fonts. Keep the text in line with MANUAL_TEAM_SHELL.md.
"""
from pathlib import Path
import sys

from reportlab.lib.colors import Color
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

VERSION = 'v0.6.6'
FONTS = Path('/usr/share/fonts/truetype/dejavu')
INK, GREEN, RED = Color(.078, .192, .29), Color(0, .42, .404), Color(.592, .173, .125)
ROSE, MIST, RULE = Color(.996, .941, .914), Color(.929, .961, .965), Color(.576, .718, .714)
LEFT, RIGHT, PITCH = 35, 560.3, 15.4

SHEETS = {
    'DE': dict(
        kind='KURZANLEITUNG',
        stop=('Im Chat senden. Erst nach Bestätigung tippen.', [
            'Stopp greift bei der nächsten Prüfung. Die Zeile bleibt stehen, laufende Befehle laufen weiter.',
            'Alle Sitzungen: #stop-hermes all. Weiter erst nach erneuter Übergabe: #continue-hermes.',
            '**Notbremse:** ins Terminal klicken, dann Ctrl+B, danach D. Getrennt tippt Hermes nichts mehr.']),
        start=('Sitzung starten', [
            'Zwei Fragen: Was machen wir? Was ist auf welchem Host zu tun?',
            'Dann Hermes’ Befehl im Webapp-Terminal ausführen, nie am Ziel. Auf die grüne Leiste warten.',
            'Im selben Fenster privat anmelden: ssh BENUTZER@HOST. Hermes liest und tippt dabei nichts.',
            'Fernziel: direktes SSH, normales Bash-Konto, Prompt endet mit $. Root (#) geht nicht.',
            'clear tippen, Eingabezeile leer lassen, dann im Chat „bereit“ schreiben: Hermes übernimmt.',
            'Hermes prüft danach Host, Benutzer und System mit einem sichtbaren Befehl.']),
        enter=('Wer drückt Enter?', [
            ('debug', 'Standard: Hermes führt sichtbare Leseprüfungen selbst aus.'),
            ('teaching', 'Ebenso, mit Erklärung vor und nach jedem Befehl. Fragen im Chat.'),
            ('observe', 'Nur du tippst. Keine Tests durch Hermes. Je Befehl ein Codeblock.'),
            ('manual', 'Manual Enter: Hermes tippt nur Text. Du drückst alle Aktionstasten.')]),
        manual=('Manual Enter  /  Chatmenü nach jeder vollständigen Zeile', [
            'Enter gedrückt: Zeile prüfen, selbst im Terminal ausführen, dann im Chat bestätigen.',
            'Korrektur: nicht ausführen. Änderung als Freitext angeben. Alte Zeile selbst löschen.',
            'Hermes prüft die tatsächliche Ausführung und Ausgabe, auch nach deinen Änderungen.']),
        auto=('Automatisches Enter nur in Debug und Teaching', [
            'Hermes sendet nur erkannte Lesebefehle selbst ab, zum Beispiel df, ss oder systemctl status.',
            'Auch mit sudo. Alles andere braucht vor dem Tippen dein OK für genau diese Zeile.',
            'Nach dem Tippen wartet Hermes mindestens 2 s (einstellbar) und prüft die Zeile erneut.',
            'Bei Abweichung stoppen. Kein automatischer Moduswechsel. Die Erkennung ist keine Sandbox.']),
        switch=('Host wechseln und die Tastatur wieder übergeben', [
            'Sende vor dem Wechsel #stop-hermes im Chat. Warte auf die Bestätigung.',
            'Melde dich selbst an. Hermes liest und tippt während der Anmeldung nichts.',
            'Entferne vertrauliche Ausgaben aus dem sichtbaren Bereich. Lass die Eingabezeile leer.',
            '„Angemeldet“ allein genügt nicht. Schreib „bereit“, um die Tastatur zu übergeben.']),
        chat=('Im Chat steuern und sicher beenden', [
            'Assistent öffnen   /   Hilfe lesen   /   Sitzungen und Zuständigkeit prüfen   /   Pausieren und erklären',
            '#speed-hermes 100: ms pro Zeichen (1–1000).  #wait-hermes 3: Sekunden bis Enter (1–30).',
            'Mit reset zurück auf 30 ms und 2 s. Alles im Chat senden: In der Shell wirkt es als Stopp.',
            'Nach Abbruch gemeinsam klären, wer tippen darf und was lief. Keine automatische Freigabe.',
            'Jobs prüfen, innere Logins zuerst beenden, dann abmelden. Hermes prüft das Ende in tmux.',
            'Trennen ist kein Abmelden. Nur auf Wunsch offen lassen: Die Sitzung bleibt dir zugeordnet.'])),
    'EN': dict(
        kind='QUICK REFERENCE',
        stop=('Send in chat. Wait for acknowledgment before typing.', [
            'Stop takes effect at the next check. The line stays, running commands continue.',
            'All sessions: #stop-hermes all. Resume only after a new handoff: #continue-hermes.',
            '**Emergency brake:** click into the terminal, press Ctrl+B, then D. Detached, Hermes cannot type.']),
        start=('Start a session', [
            'Two questions: What are we doing? What is to be done, on which host?',
            'Then run Hermes’ command in the webapp terminal, never on the target. Wait for the green bar.',
            'In the same window log in privately: ssh USER@HOST. Hermes neither reads nor types meanwhile.',
            'Remote target: direct SSH, ordinary Bash account, prompt ending in $. Root (#) is refused.',
            'Type clear, leave the command line empty, then write “ready” in chat: Hermes takes over.',
            'Hermes then verifies host, user and system with one visible command.']),
        enter=('Who presses Enter?', [
            ('debug', 'Default: Hermes runs visible read-only checks autonomously.'),
            ('teaching', 'Same, with explanations before and after each command. Q&A in chat.'),
            ('observe', 'Only you type. No probes by Hermes. One code block per command.'),
            ('manual', 'Manual Enter: Hermes types only text. You press all action keys.')]),
        manual=('Manual Enter  /  Chat menu after every complete line', [
            'Enter pressed: review the line, press Enter in the terminal yourself, then confirm in chat.',
            'Correction: do not submit. Describe the correction in free text. Clear the old line yourself.',
            'Hermes verifies what actually ran and checks the output, including any edits you made.']),
        auto=('Automatic Enter in Debug and Teaching only', [
            'Hermes submits only read commands it recognizes, such as df, ss or systemctl status.',
            'Also with sudo. Anything else needs your approval of that exact line before typing.',
            'After typing, Hermes waits at least 2 s (adjustable) and rechecks line and context.',
            'It stops on any change. No automatic mode switch. Recognition is not a sandbox.']),
        switch=('Switch hosts and hand the keyboard back', [
            'Before switching, send #stop-hermes in chat. Wait for acknowledgment.',
            'Log in yourself. Hermes neither reads the terminal nor types during login.',
            'Clear sensitive output from view. Leave the command line empty.',
            'Selecting Logged in is not enough. Write “ready” to hand over the keyboard.']),
        chat=('Chat controls and logout', [
            'Open wizard   /   Read quick guide   /   Check sessions and owners   /   Pause for an explanation',
            '#speed-hermes 100: ms per character (1–1000).  #wait-hermes 3: seconds before Enter (1–30).',
            'Use reset for 30 ms and 2 s. Send controls in chat: in the shell they act as Stop.',
            'After interruption, agree who may type and what ran. A claim is never released automatically.',
            'Check jobs, exit nested logins first, then log out. Hermes verifies closure in tmux.',
            'Detaching is not logging out. Sessions kept open on request stay your responsibility.'])),
}


class Sheet:
    def __init__(self, path, language):
        self.pdf = Canvas(str(path), pagesize=A4, invariant=1)
        self.pdf.setTitle(f'Team Shell {VERSION} | {language}')
        self.pdf.setAuthor('Tuxbull')

    def put(self, x, y, text, font='Text', size=10, color=INK, right=False):
        """Draw text with its baseline y points below the top edge."""
        width = pdfmetrics.stringWidth(text, font, size)
        start = x - width if right else x
        if start < LEFT - 2 or start + width > RIGHT + 1:
            raise ValueError(f'Does not fit: {text}')
        self.pdf.setFont(font, size)
        self.pdf.setFillColor(color)
        self.pdf.drawString(start, A4[1] - y, text)
        return start + width

    def body(self, y, lines):
        for line in lines:
            x = LEFT
            if line.startswith('**'):
                lead, line = line[2:].split('**')
                x = self.put(x, y, lead, 'Bold')
            self.put(x, y, line)
            y += PITCH
        return y

    def box(self, y, height, color):
        self.pdf.setFillColor(color)
        self.pdf.roundRect(25, A4[1] - y - height, 545.3, height, 6, stroke=0, fill=1)

    def heading(self, y, number, title):
        self.put(LEFT, y, number, 'Bold', 13, GREEN)
        self.put(66.5, y, title, 'Bold', 13, GREEN)
        return y + 20.5

    def panel(self, y, title, lines):
        self.box(y - 6, 12 + PITCH * (len(lines) + 1), MIST)
        self.put(LEFT, y + 10.5, title, 'Bold')
        return self.body(y + 10.5 + PITCH, lines) + 13


def render(path, language, text):
    sheet = Sheet(path, language)
    sheet.put(LEFT, 32.5, 'TUXBULL    /    HERMES AGENT', 'Bold', 9.4, GREEN)
    sheet.put(558, 32.5, f'{text["kind"]}   /   {language}', 'Bold', 9.4, GREEN, right=True)
    sheet.put(34, 64, 'Team Shell', 'Bold', 26)
    sheet.put(552.5, 61.5, '/tbo-tmux-team-shell', 'Mono', 12, GREEN, right=True)

    title, lines = text['stop']
    sheet.box(76, 79, ROSE)
    sheet.put(LEFT, 97, '#stop-hermes', 'Mono', 13, RED)
    sheet.put(155, 97, title, 'Bold', 10.6, RED)
    y = sheet.body(115, lines) + 18

    title, lines = text['start']
    y = sheet.body(sheet.heading(y, '01', title), lines) + 12
    title, modes = text['enter']
    y = sheet.heading(y, '02', title)
    for mode, meaning in modes:
        sheet.put(LEFT, y, '#mode-hermes ' + mode, 'Mono', 10, GREEN)
        sheet.put(185, y, meaning)
        y += PITCH
    y = sheet.panel(y + 1, *text['manual']) + 4
    title, lines = text['auto']
    y = sheet.body(sheet.heading(y, '03', title), lines)
    y = sheet.panel(y + 1, *text['switch']) + 4
    title, lines = text['chat']
    y = sheet.heading(y, '04', title)
    sheet.put(LEFT, y, '#setup-hermes   /   #help-hermes   /   #status-hermes   /   #explain-hermes', 'Mono')
    y = sheet.body(y + PITCH, lines)
    if y - PITCH > 793:
        raise ValueError(f'{language}: page overflow at {y - PITCH:.0f}')

    sheet.pdf.setStrokeColor(RULE)
    sheet.pdf.setLineWidth(.6)
    sheet.pdf.line(LEFT, A4[1] - 800, RIGHT, A4[1] - 800)
    sheet.put(LEFT, 819.5, 'docs/MANUAL_TEAM_SHELL.md', size=9.5, color=GREEN)
    sheet.put(RIGHT, 819.5, f'{VERSION}   /   A4', 'Bold', 9.5, GREEN, right=True)
    sheet.pdf.save()


if __name__ == '__main__':
    for alias, name in (('Text', 'DejaVuSans'), ('Bold', 'DejaVuSans-Bold'), ('Mono', 'DejaVuSansMono-Bold')):
        pdfmetrics.registerFont(TTFont(alias, str(FONTS / f'{name}.ttf')))
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
    for code, content in SHEETS.items():
        render(target / f'TEAM_SHELL_{code}.pdf', code, content)

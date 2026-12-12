"""EventFlow: align event catalog controls, preserving existing source edits."""
from pathlib import Path
from datetime import datetime
import shutil

root = Path(__file__).resolve().parent
js = root / 'web' / 'app.js'
css = root / 'web' / 'style.css'
if not (root / 'server.py').is_file() or not js.is_file() or not css.is_file():
    raise SystemExit('Place this script in the actual EventFlowWeb folder beside server.py, then run again.')

old = '<td><img src="${pic(e.image)}" alt="">${esc(e.name)}</td>'
new = '<td><div class="event-cell"><img src="${pic(e.image)}" alt=""><span>${esc(e.name)}</span></div></td>'
marker = '/* EventFlow event table alignment */'
addition = '''
/* EventFlow event table alignment */
.tablewrap table:has(.event-cell) {
  min-width: 1190px;
  table-layout: fixed;
}
.tablewrap table:has(.event-cell) th:nth-child(2) { width: 135px; }
.tablewrap table:has(.event-cell) th:nth-child(3) { width: 142px; }
.tablewrap table:has(.event-cell) th:nth-child(4) { width: 110px; }
.tablewrap table:has(.event-cell) th:nth-child(5),
.tablewrap table:has(.event-cell) th:nth-child(6) { width: 122px; }
.tablewrap table:has(.event-cell) th:nth-child(7) { width: 265px; }
.tablewrap table:has(.event-cell) td:nth-child(5),
.tablewrap table:has(.event-cell) td:nth-child(6) { white-space: nowrap; }
.event-cell { display: flex; align-items: center; gap: 12px; }
.event-cell img { flex: 0 0 72px; width: 72px; height: 48px; margin: 0; object-fit: cover; }
.event-cell span { min-width: 0; overflow-wrap: anywhere; line-height: 1.35; }
.tablewrap table:has(.event-cell) .management-actions {
  display: flex; flex-wrap: nowrap; align-items: center;
  justify-content: flex-start; gap: 6px; white-space: nowrap;
}
.tablewrap table:has(.event-cell) .management-actions > a,
.tablewrap table:has(.event-cell) .management-actions > button {
  display: inline-flex; align-items: center; justify-content: center;
  flex: 0 0 auto; min-height: 36px; padding: 7px 10px;
  font-size: 13px; line-height: 20px; border-radius: var(--radius);
  white-space: nowrap; font-weight: 700;
}
.tablewrap table:has(.event-cell) .management-actions > a {
  border: 1px solid var(--line); background: var(--raised);
}
.tablewrap table:has(.event-cell) .management-actions > a:hover { border-color: var(--lime); }
.tablewrap table:has(.event-cell) .management-actions > small { font-size: 12px; white-space: nowrap; }
'''
source = js.read_text(encoding='utf-8')
styles = css.read_text(encoding='utf-8')
# Only change the event table, even if other templates use the same thumbnail markup.
start = source.find('function eventTable(')
end = source.find('\nfunction ', start+1) if start >= 0 else -1
if start < 0 or end < 0:
    raise SystemExit('Could not identify eventTable. No changes made; send your current app.js.')
segment = source[start:end]
if new in segment:
    updated = source
elif segment.count(old) == 1:
    updated = source[:start] + segment.replace(old, new, 1) + source[end:]
else:
    raise SystemExit('Event table differs from expected version. No changes made; send your current app.js.')
updated_styles = styles if marker in styles else styles.rstrip() + '\n' + addition
if updated == source and updated_styles == styles:
    raise SystemExit('Alignment fix is already installed.')
backup = root / ('alignment-backup-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir()
shutil.copy2(js, backup / 'app.js')
shutil.copy2(css, backup / 'style.css')
js.write_text(updated, encoding='utf-8')
css.write_text(updated_styles, encoding='utf-8')
print('Event table alignment updated. Refresh Chrome using Ctrl+F5.')
print('Original files backed up to:', backup)

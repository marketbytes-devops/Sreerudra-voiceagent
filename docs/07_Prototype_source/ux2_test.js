const fs = require('fs'), path = require('path');
const root = process.argv[2];
const load = (f, props = {}) => {
  const src = fs.readFileSync(path.join(root, f), 'utf8');
  const code = src.split(/<script type="text\/x-dc"[^>]*>/)[1].split('</script>')[0];
  class DCLogic { constructor() { this.props = props; } setState(p) { this.state = { ...this.state, ...p }; } }
  const C = new Function('DCLogic', code + '; return Component;')(DCLogic);
  const c = new C(); return { src, v: () => c.renderVals() };
};
let fails = 0, n = 0;
const ok = (name, cond) => { n++; if (!cond) { fails++; console.log('FAIL ' + name); } };
const files = fs.readdirSync(root).filter(f => f.endsWith('.dc.html'));
const nav = load('Nav.dc.html');
const navSrc = nav.src;
// every screen highlights exactly one menu item that links back to itself
for (const f of files) {
  const s = fs.readFileSync(path.join(root, f), 'utf8');
  const m = s.match(/<dc-import name="Nav" active="(\w+)"/);
  if (!m) continue;
  const v = load('Nav.dc.html', { active: m[1] }).v();
  ok(f + ' key known', v.s[m[1]] && v.s[m[1]].bar !== 'none');
  ok(f + ' menu link', navSrc.includes(`<a href="${f}" style="display: flex; align-items: center; gap: 12px; padding: 13px 12px`) && new RegExp(`<a href="${f}"[^>]*s\\.${m[1]}\\.bg`).test(navSrc));
  const mod = Object.keys(v.is).filter(k => v.is[k]);
  const group = navSrc.split(`<sc-if value="{{ is.${mod[0]} }}"`)[1].split('</sc-if>')[0];
  ok(f + ' in own module group', group.includes(`<a href="${f}"`));
  ok(f + ' has narrow css', s.includes('[data-sr="menu"]{flex-basis:80px'));
  ok(f + ' never wraps', s.includes('flex-wrap: nowrap') && !s.includes('flex: 999 1 560px'));
}
ok('menu closed at start', nav.v().openAttr === 'false'); nav.v().toggle(); ok('menu opens', nav.v().openAttr === 'true'); nav.v().toggle(); ok('menu closes', nav.v().openAttr === 'false');
{ const c = load('Settings.dc.html'); const r = c.v().rows[0]; r.open(); ok('Settings opens set-up drawer', c.v().hasSel && c.v().selName === r.name); c.v().closeSel(); ok('Settings drawer closes', !c.v().hasSel); }
for (const f of ['Users','Branches','Doctors','Automations','Audit']) { const c = load(f + '.dc.html'); const a = c.v().rows[0].action; c.v().rows[0].run(); ok(f + ' row action', c.v().rows[0].action !== a && c.v().rows.length >= 3); }
for (const f of ['Reports','ResponseTime','LostReasons','CallReports','DoctorLoad','Campaigns']) { const c = load(f + '.dc.html'); c.v().doExport(); ok(f + ' export', /prepared/.test(c.v().exportLabel)); }
{ const c = load('Care.dc.html'); const count = i => c.v().columns[i].cards.length; const b = count(1); c.v().columns[0].cards[0].advance(); ok('kanban move', count(1) === b + 1); }
{ const c = load('Feedback.dc.html'); c.v().advanceComplaint(); ok('complaint step', c.v().complaint === 'Acknowledged'); }
{ const c = load('Knowledge.dc.html'); const a = c.v().entries[1].status; c.v().entries[1].advance(); ok('kb step', c.v().entries[1].status !== a && c.v().entries.length === 4); }
{ const c = load('Receptionist.dc.html'); c.v().publish(); ok('publish', c.v().tested && c.v().publishLabel === 'Published'); }
{ const c = load('Appointments.dc.html'); ok('no panel at start', !c.v().hasSel); c.v().rows[0].cells[1].pick(); ok('panel opens', c.v().hasSel && c.v().actions.length === 1 && !c.v().noActions); c.v().closeSel(); ok('panel closes', !c.v().hasSel); c.v().rows[5].cells[1].pick(); ok('leave slot message', c.v().hasSel && c.v().noActions); c.v().closeSel(); c.v().rows[0].cells[1].pick(); c.v().actions[0].run(); ok('action closes panel', !c.v().hasSel); }
{ const c = load('Leads.dc.html'); c.v().toggleAdd(); ok('add lead opens', c.v().adding); c.v().toggleAdd(); ok('add lead closes', !c.v().adding); }
{ const c = load('Lead.dc.html'); c.v().openBook(); ok('book opens', c.v().booking && !c.v().closing); c.v().openBook(); ok('book closes', !c.v().booking); c.v().openClose(); ok('close opens', c.v().closing); c.v().doClose(); ok('reason needed', c.v().needReason && c.v().closing); c.v().openClose(); ok('close closes', !c.v().closing); c.v().openBook(); c.v().slots[1].pick(); c.v().confirm(); ok('booking confirmed', !c.v().booking && c.v().stage === 'Booked'); }
{ const c = load('Tasks.dc.html'); c.v().tasks[0].open(); ok('task panel opens', c.v().tasks[0].isOpen); c.v().tasks[0].open(); ok('task panel closes', !c.v().tasks[0].isOpen); c.v().tasks[0].open(); c.v().tasks[0].save(); ok('task needs outcome', c.v().missing); c.v().setOutcome({ target: { value: 'reached' } }); c.v().setNext({ target: { value: 'call' } }); c.v().tasks[0].save(); ok('task saved', c.v().openCount === 5); }
{ const c = load('Platform.dc.html'); c.v().toggle(); ok('tenant panel', c.v().adding); c.v().toggle(); ok('tenant panel closes', !c.v().adding); }
console.log(`${n - fails}/${n} passed`);

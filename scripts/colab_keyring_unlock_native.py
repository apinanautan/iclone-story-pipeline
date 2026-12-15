"""Fill only the user's visible native Colab Reset keyring prompt; stdin, no logging."""
import sys
def _report_failure(kind,exc,tb):
 while tb.tb_next:tb=tb.tb_next
 print("NATIVE_FAILURE",kind.__name__,tb.tb_lineno)
sys.excepthook=_report_failure
from gi.repository import Gio, GLib
s=Gio.bus_get_sync(Gio.BusType.SESSION,None)
flags=Gio.DBusCallFlags.NONE
addr=s.call_sync('org.a11y.Bus','/org/a11y/bus','org.a11y.Bus','GetAddress',None,None,flags,1800,None).unpack()[0]
bus=Gio.DBusConnection.new_for_address_sync(addr,Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT|Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,None,None)
ACC='org.a11y.atspi.Accessible'
def call(d,p,iface,action,args=None):
 return bus.call_sync(d,p,iface,action,args,None,flags,1500,None).unpack()
def field(d,p,iface,prop):
 return call(d,p,'org.freedesktop.DBus.Properties','Get',GLib.Variant('(ss)',(iface,prop)))[0]
def children(d,p):return call(d,p,ACC,'GetChildren')[0]
def tree(d,p,n=0):
 yield d,p,field(d,p,ACC,'Name'),call(d,p,ACC,'GetRoleName')[0]
 if n<8:
  for c in children(d,p):yield from tree(*c,n+1)
apps=[(d,p) for d,p in children('org.a11y.atspi.Registry','/org/a11y/atspi/accessible/root') if field(d,p,ACC,'Name')=='gcr-prompter']
assert len(apps)==1,'Native keyring prompt not open'
dialogs=[(d,p) for d,p,n,r in tree(*apps[0]) if n=='Unlock Keyring' and r=='dialog']
assert len(dialogs)==1,'Unexpected keyring dialog'
rows=list(tree(*dialogs[0]))
assert any('“Colab Reset”' in n and 'locked' in n for _,_,n,_ in rows), 'Wrong keyring'
def visible(d,p):
 f=call(d,p,ACC,'GetState')[0][0]
 return bool(f & (1<<30) and f & (1<<25))
password=[(d,p) for d,p,n,r in rows if r=='password text' and visible(d,p)]
submit=[(d,p) for d,p,n,r in rows if r=='push button' and n=='Unlock' and visible(d,p)]
if not submit:submit=[(d,p) for d,p,n,r in rows if r=='button' and n=='Unlock' and visible(d,p)]
assert len(password)==len(submit)==1,'Password field or Unlock action ambiguous'
pin=sys.stdin.buffer.readline().decode('utf-8-sig').strip()
assert len(pin)==4 and pin.isascii() and pin.isdecimal(),'Expected saved PIN'
assert call(*password[0],'org.a11y.atspi.EditableText','SetTextContents',GLib.Variant('(s)',(pin,)))[0]
assert field(*password[0],'org.a11y.atspi.Text','CharacterCount')==len(pin),'Native input length mismatch'
del pin
assert call(*submit[0],'org.a11y.atspi.Action','DoAction',GLib.Variant('(i)',(0,)))[0]
print('STORED_PIN_SUBMITTED_TO_NATIVE_DIALOG')

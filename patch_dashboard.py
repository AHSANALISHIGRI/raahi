from pathlib import Path

file = Path(__file__).resolve().parent / "raahibazar-connect" / "dashboard.html"

with open(file, "r", encoding="utf-8") as f:
    content = f.read()

# 1. Update status class map to include pending_approval and pending_payment
old_sclass = "var sClass = {confirmed:'b-green',pending:'b-gold',completed:'b-blue',cancelled:'b-rose'}[b.status]||'b-gray';"
new_sclass = (
    "var sClass = {confirmed:'b-green',pending:'b-gold',pending_payment:'b-gold',"
    "pending_approval:'b-rose',completed:'b-blue',cancelled:'b-rose'}[b.status]||'b-gray';\r\n"
    "        var statusLabel = b.status==='pending_approval'?'\\uD83D\\uDD14 Needs Approval':"
    "(b.status==='pending_payment'?'\\u23F3 Awaiting Payment':b.status);"
)
if old_sclass in content:
    content = content.replace(old_sclass, new_sclass)
    print("sClass map updated")
else:
    print("sClass map NOT FOUND")

# 2. Replace actions block (handles pending_approval with Accept/Decline)
old_actions = (
    "        var actions = '';\r\n"
    "        if(b.status==='pending' || b.status==='pending_payment'){\r\n"
    "            actions += '<button class=\"act-btn ab-green\" onclick=\"confirmBooking(\\''+b.id+'\\')\">"
    "Confirm</button> ';\r\n"
    "            actions += '<button class=\"act-btn ab-rose\" onclick=\"cancelBooking(\\''+b.id+'\\')\">"
    "Decline / Cancel</button> ';\r\n"
    "        }\r\n"
    "        if(b.status==='confirmed'){\r\n"
    "            actions += '<button class=\"act-btn ab-blue\" onclick=\"completeBooking(\\''+b.id+'\\')\">"
    "Complete</button> ';\r\n"
    "        }\r\n"
    "        actions += '<button class=\"act-btn ab-gold\" onclick=\"viewBooking(\\''+b.id+'\\')\">"
    "Details</button>';"
)
new_actions = (
    "        var actions = '';\r\n"
    "        if(b.status==='pending_approval'){\r\n"
    "            actions += '<button class=\"act-btn ab-green\" style=\"font-weight:700\" "
    "onclick=\"approveBooking(\\''+b.id+'\\')\">\u2705 Accept</button> ';\r\n"
    "            actions += '<button class=\"act-btn ab-rose\" onclick=\"cancelBooking(\\''+b.id+'\\')\">"
    "\u274C Decline</button> ';\r\n"
    "        }\r\n"
    "        if(b.status==='pending' || b.status==='pending_payment'){\r\n"
    "            actions += '<button class=\"act-btn ab-rose\" onclick=\"cancelBooking(\\''+b.id+'\\')\">"
    "Cancel</button> ';\r\n"
    "        }\r\n"
    "        if(b.status==='confirmed'){\r\n"
    "            actions += '<button class=\"act-btn ab-blue\" onclick=\"completeBooking(\\''+b.id+'\\')\">"
    "Complete</button> ';\r\n"
    "        }\r\n"
    "        actions += '<button class=\"act-btn ab-gold\" onclick=\"viewBooking(\\''+b.id+'\\')\">"
    "Details</button>';"
)
if old_actions in content:
    content = content.replace(old_actions, new_actions)
    print("actions block updated")
else:
    print("actions block NOT FOUND - trying raw search")
    # show what's in the area
    idx = content.find("var actions = '';")
    print(repr(content[idx:idx+500]))

# 3. Replace status badge to show label
old_badge = "            + '<td><span class=\"badge '+sClass+'\">'+b.status+'</span></td>'"
new_badge = "            + '<td><span class=\"badge '+sClass+'\">'+statusLabel+'</span></td>'"
if old_badge in content:
    content = content.replace(old_badge, new_badge)
    print("status badge updated")
else:
    print("status badge NOT FOUND")

with open(file, "w", encoding="utf-8") as f:
    f.write(content)

print("File written successfully")

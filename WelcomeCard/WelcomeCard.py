# Pckgd
# Title: Welcome Card
# Description: Manages the welcome card process for new visitors, coordinating volunteer follow-up and communication.
# Updates from: GitHub/TenthPres/TouchPointScripts/WelcomeCard/WelcomeCard.py
# Version: 1.1.0
# License: AGPL-3.0
# Author: James at Tenth

# Flow (see the "Welcome Card Process" emails):
#   Sunday           Visitors register on OnlineReg/501 (kiosk or paper card typed in later).
#   Monday noon      MondayNoon: each sanctuary-area volunteer gets an email with a personal link to a page
#                    (v=volmark) where they mark who they talked to, add demographics, and customize the message.
#   Tuesday morning  TuesdayMorning: each pending visitor family gets a welcome email, "from" the volunteer who
#                    opted in, otherwise from the preacher.
#
# Volunteers log in to TouchPoint (script pages are staff-only; the email link returns them to the page after the
# login screen).  State (marks, who has been emailed, answers waiting to be saved) lives in one JSON text content.

import base64
import json
import re
from datetime import datetime

# ==================== Settings ====================

RegistrationOrgId = 501          # the Welcome Card registration
SchedulerOrgId = 374             # sanctuary-area Scheduler involvement; those serving in the past week get the email
AlwaysIncludedOrgId = 503        # members get the Monday email regardless of schedule
LookbackDays = 14               # visitors enrolled within this window and not yet emailed are "pending"

StateFile = "WelcomeCardState.json"
QueuedByPeopleId = 22029         # same sender-of-record the other scripts use
AdminFromAddress = "dbhelp@tenth.org"
AdminFromName = "Tenth Church Administration"
ChurchFromAddress = "welcome@tenth.org"   # TODO: confirm; volunteers' own addresses can't be used as the From address
PageUrl = "https://my.tenth.org/PyScript/WelcomeCard"

# Preacher lookup is TBD (an API, which depends on the service and maybe submission time).  Until it exists, the
# senior pastor is the default.  0 means "not configured"; the Tuesday send then refuses to run rather than
# sending as the wrong person.
DefaultPreacherPeopleId = 0

# The class the visitor is invited to.  Normally Intro to Tenth; set to JX (or both) for special weeks.
# The date and page of the next one come from the website (SiteInfo below); these are the fallbacks if that
# lookup fails, and an empty "when" makes the email leave the date out.
InviteClass = {
    "name": "Intro to Tenth",
    "when": "",
    "url": "https://www.tenth.org/intro",
}
IntroInvolvementId = 508         # "Intro to Tenth Lunch"; its next meeting is looked up on the website
# The website answers, for an involvement id (its next meeting) or a meeting id, with the page address and start time.
TouchpointApiUrl = "https://www.tenth.org/touchpointApi.php"
# Where the welcome email's links point (mostly the website, not TouchPoint).  The college class is read from its
# involvement: the website's lookup gives its current name and page (TouchPoint's name and CollegeClassUrl are the
# fallbacks), and it is left out while the involvement isn't active.
Links = {
    "playgroup": {"url": "https://www.tenth.org/playgroup"},
}
CollegeClassOrgId = 391
CollegeClassUrl = "https://www.tenth.org/abs/logos-life-seeing-the-world-through-the-word/"
OrgActiveStatusId = 30
# Links to tenth.org in the message that is actually sent get these UTM tags (utm_campaign is wf-yyyy-mm-dd, the
# send date), whether the message came from the template or from a volunteer's edit.
UtmSource = "welcome"
IntroOrgId = 0                   # if set, visitors who attended this org in the last 7 days are skipped on Tuesday

# The welcome email is an Email Template (Admin > Email Templates) written in Handlebars; the script renders it
# per visitor family.  Data available to the template:
#   greeting   first names, e.g. "Anna, Ben"        talked   true if a volunteer marked that they talked to them
#   sender.name   whoever the email is from          intro.name / intro.url / intro.when   (InviteClass above)
#   demo.<Key>    true for each demographic ticked (keys in DemoTemplateKeys)
#   demo.Kids     true if Preschool, Elementary or Youth is ticked
#   links.playgroup.url / links.college.name,url   (Links below; college is absent when
#                 its involvement isn't active, i.e. the class isn't meeting)
WelcomeTemplateName = "Welcome Card"
WelcomeSubject = "Thanks for visiting Tenth!"
DemoTemplateKeys = {
    "Children (Preschool-aged)": "Preschool",
    "Children (Elementary-aged)": "Elementary",
    "Youth (Grades 6-12)": "Youth",
    "College": "College",
    "20s/30s": "Age20s30s",
    "40s/50s": "Age40s50s",
    "60+": "Age60Plus",
    "Men": "Men",
    "Women": "Women",
    "Married": "Married",
}

# Volunteer-page labels (same wording as the kiosk form) -> code stored in the "Demographics" Family extra value
# (checkbox list, prefix "Demog").  Order is display order.
Demographics = [
    "Children (Preschool-aged)", "Children (Elementary-aged)", "Youth (Grades 6-12)", "College",
    "20s/30s", "40s/50s", "60+", "Men", "Women", "Married",
]
DemographicCodes = {
    "Children (Preschool-aged)": "Preschool",
    "Children (Elementary-aged)": "Elementary",
    "Youth (Grades 6-12)": "Youth",
    "College": "College",
    "20s/30s": "20s30s",
    "40s/50s": "40s50s",
    "60+": "60+",
    "Men": "Men",
    "Women": "Women",
    "Married": "Married",
}
DemographicsEvPrefix = "Demog"   # each ticked option is a Bit extra value named "<prefix>:<code>"

# "Welcome Source" (checkbox list, prefix "Source") and its text companion "Welcome Source Other".
SourceCodes = {
    "Friend or Family": "Friend-Family",
    "Social Media": "Social Media",
    "Walk/Drive By": "Neighborhood",
    "Google/Web Search": "Web Search",
    "AI Chat/Assistant": "AI",
    "Radio/Print": "Radio-Print",
    "Other": "Other",
}
SourceEvPrefix = "Source"
SourceOtherEvName = "Welcome Source Other"

# Question ids on the OnlineReg/501 form.  Registration answers reach the OnEnroll script keyed by these ids
# (multi-select answers: every key that starts with the id).
QuestionSource = "72af01d4-c6c5-4415-aeb1-a6079655414c"        # How did you hear about Tenth?
QuestionMessage = "2bb46ac2-af9a-4e65-9764-5845b0314c54"       # Questions, Comments, or Prayer Requests
QuestionMessageType = "08dd8d31-b343-4bd3-a49e-ecad59084236"   # Question / Comment / Prayer Request / Facility Issue
QuestionVolunteer = "2e7eb28a-44f7-418a-9285-9455cad7cac5"     # Your first and last name (volunteer, hidden section)
QuestionDemographics = "84215089-0ee9-4f23-b044-a3e4ae4d323a"  # demographics checkboxes (hidden section)
QuestionNotes = "ab47eabb-7133-4686-bd66-5173faafc1cb"         # Notes from Interaction (hidden section)
QuestionShare = "95d8a06b-91a1-4c00-9b40-dbb8dc9daa55"         # Who can we share it with? (shown for Prayer Request)

# The keyworded Note written for each card; the keyword is looked up by its code.
NoteKeywordCode = "Welcome"
NoteOwnerPeopleId = 22029
# Extra keyword codes added by the visitor's answer to "Is this a Question, Comment, or Prayer Request?".
# Codes that don't exist yet are skipped.
NoteKeywordCodesByType = {
    "Prayer Request": "Prayer Request",
    "Facility Issue": "Facility Issue",
}
# A card marked "Facility Issue" is emailed straight away to facilities@tenth.org (from welcome@tenth.org) and is
# left out of the volunteer/welcome follow-up.  Email goes to people records, not bare addresses, so this is a
# TouchPoint search for whoever holds that address, e.g. "PeopleId = 12345".  Empty = nothing is sent.
FacilitiesRecipientQuery = "PeopleId = 37964"
FacilitiesFromName = "Tenth Welcome Card"

# Names of the questions to create on the "Welcome" keyword.  Answers are stored in the ones that exist.
# Checkbox options should be named exactly like the form's labels.
QNameDemographics = "Demographics"            # checkboxes, same labels as the form
QNameSource = "Heard About Tenth"             # checkboxes, same labels as the form
QNameSourceOther = "Heard About Tenth: Other" # single-line text; anything entered besides the listed options
QNameNotes = "Interaction Notes"              # multi-line text
QNameMessageType = "Message Type"             # dropdown: Question, Comment, Prayer Request, Facility Issue
QNameShare = "Share Prayer Request with"      # checkboxes on the Prayer Request keyword
# The form's sharing answer -> the options ticked on the Prayer Request keyword's sharing question.
ShareOptionsByAnswer = {
    "Church leaders only": ["Elders", "Diaconate", "Women's Committee"],
    "Church leaders and my groups": ["Elders", "Diaconate", "Women's Committee", "Small Group or Class"],
    "The congregation": ["Publicly"],
}

# Safety switch: while False, the scheduled Monday and Tuesday runs only report what they would send.
EmailsEnabled = False

model.Transactional = True


# ==================== Helpers ====================

def esc(s):
    if s is None:
        return ""
    s = s if isinstance(s, basestring) else str(s)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def json_for_script(obj):
    # safe to embed inside a <script> block
    return json.dumps(obj).replace("</", "<\\/")


def today():
    return datetime.now().date()


def LoadState():
    raw = model.TextContent(StateFile) or "{}"
    state = json.loads(raw)
    for k in ("marks", "sent", "pending"):
        state.setdefault(k, {})
    return state


def SaveState(state):
    model.WriteContentText(StateFile, json.dumps(state, indent=1))


def NameLooksCombined(first):
    # "Jack & Jill" in the first name field is one person record standing in for several people
    f = (first or "").lower()
    return "&" in f or " and " in f or "+" in f or "," in f


def GetPendingVisitors(state):
    """Registrants in the Welcome Card org who haven't been emailed yet, grouped by family."""
    rows = q.QuerySql("""
        SELECT p.PeopleId, p.FirstName, p.NickName, p.LastName, p.FamilyId, p.EmailAddress, om.EnrollmentDate
        FROM OrganizationMembers om
        JOIN People p ON p.PeopleId = om.PeopleId
        WHERE om.OrganizationId = {0}
          AND om.EnrollmentDate >= DATEADD(day, -{1}, CAST(GETDATE() AS DATE))
        ORDER BY p.LastName, p.FirstName
    """.format(RegistrationOrgId, LookbackDays))

    families = {}
    for r in rows:
        if str(r.PeopleId) in state["sent"]:
            continue
        fam = families.setdefault(str(r.FamilyId), {"familyId": r.FamilyId, "people": []})
        first = r.NickName or r.FirstName or ""
        fam["people"].append({
            "peopleId": r.PeopleId,
            "first": first,
            "last": r.LastName or "",
            "email": r.EmailAddress or "",
            "combined": NameLooksCombined(first),
        })
    return families


def FamilyLabel(fam):
    names = ", ".join("{} {}".format(p["first"], p["last"]).strip() for p in fam["people"])
    return names


def GetScheduledVolunteers():
    """Everyone who gets the Monday email: people who served in the sanctuary-area Scheduler involvement during
    the past week, plus standing members of the always-included group.  Rows have PeopleId, NickName,
    FirstName, LastName."""
    return q.QuerySql("""
        SELECT p.PeopleId, p.NickName, p.FirstName, p.LastName
        FROM People p
        WHERE p.PeopleId IN (
            SELECT tsmv.PeopleId
            FROM TimeSlotMeetingVolunteers tsmv
            JOIN TimeSlotMeetings tsm ON tsm.TimeSlotMeetingId = tsmv.TimeSlotMeetingId
            JOIN Meetings m ON m.MeetingId = tsm.MeetingId
            WHERE tsmv.IsActive = 1
              AND m.OrganizationId = {0}
              AND tsm.MeetingDateTime >= DATEADD(day, -6, CAST(GETDATE() AS DATE))
              AND tsm.MeetingDateTime < DATEADD(day, 1, CAST(GETDATE() AS DATE))
            UNION
            SELECT om.PeopleId FROM OrganizationMembers om WHERE om.OrganizationId = {1}
        )
    """.format(SchedulerOrgId, AlwaysIncludedOrgId))


def MatchVolunteerName(typed, volunteers):
    """Map the kiosk's free-text volunteer name onto the scheduled roster.  Returns a PeopleId or None.
    Matching against the roster (not the whole database) keeps this reliable: first name usually suffices."""
    typed = (typed or "").strip().lower()
    if typed == "":
        return None
    parts = typed.split()
    hits = []
    for v in volunteers:
        first = (v.NickName or v.FirstName or "").lower()
        last = (v.LastName or "").lower()
        if parts[0] != first and parts[0] != (v.FirstName or "").lower():
            continue
        if len(parts) > 1 and not last.startswith(parts[-1].rstrip(".")):
            continue
        hits.append(v.PeopleId)
    return hits[0] if len(hits) == 1 else None


def GetPreacherPeopleId():
    # TODO: call the preacher API once it exists (service/submission time dependent)
    return DefaultPreacherPeopleId


def VolunteerForRequest(state):
    """The volunteer making this request: the logged-in user, or None."""
    if model.UserPeopleId > 0:
        return model.UserPeopleId
    return None


# ==================== The welcome message (Handlebars email template) ====================

def CleanHtml(h):
    """A volunteer-edited message is HTML typed into the page; drop anything that could run script."""
    h = h or ""
    h = re.sub(r"(?is)<(script|iframe|object|embed|style)\b.*?</\1>", "", h)
    h = re.sub(r"(?is)<(script|iframe|object|embed|style)\b[^>]*>", "", h)
    h = re.sub(r"(?i)\son\w+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", h)
    h = re.sub(r"(?i)javascript:", "", h)
    return h[:20000]


def DecodeBody(b64):
    """The page sends the edited message base64-encoded: raw HTML in a form post is refused by ASP.NET."""
    try:
        return base64.b64decode(b64 or "").decode("utf-8")
    except Exception:
        return ""


def TagLinks(html, sendDate):
    """Add utm_source and utm_campaign to every tenth.org link in the message (existing UTM links are left alone)."""
    campaign = "wf-" + sendDate.strftime("%Y-%m-%d")

    def fix(mt):
        quote, url = mt.group(1), mt.group(2).replace("&amp;", "&")
        if not re.match(r"(?i)https?://([a-z0-9-]+\.)*tenth\.org(?=[/?#:]|$)", url) or "utm_source=" in url:
            return mt.group(0)
        frag = ""
        if "#" in url:
            url, frag = url.split("#", 1)
            frag = "#" + frag
        url += ("&" if "?" in url else "?") + "utm_source={}&utm_campaign={}".format(UtmSource, campaign) + frag
        return "href={0}{1}{0}".format(quote, url.replace("&", "&amp;"))

    return re.sub(r"(?i)href\s*=\s*([\"'])(.*?)\1", fix, html)


_siteCache = {}


def FormatWhen(iso):
    """'2027-02-28T12:30:00-05:00' -> 'Sunday, February 28 at 12:30pm' (the time is already church-local)."""
    dt = datetime.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S")
    hour = dt.hour % 12 or 12
    t = str(hour) + (":%02d" % dt.minute if dt.minute else "") + ("am" if dt.hour < 12 else "pm")
    return dt.strftime("%A, %B ") + str(dt.day) + " at " + t


def SiteInfo(involvementId=None, meetingId=None):
    """What the website knows about an involvement (its next meeting) or a meeting: {"url", "title", "when"}.
    Missing keys mean the website had nothing, or couldn't be reached; callers use their own fallback."""
    key = ("i", involvementId) if involvementId else ("m", meetingId)
    if key in _siteCache:
        return _siteCache[key]
    result = {}
    try:
        query = "InvolvementId={}".format(int(involvementId)) if involvementId else "meetingID={}".format(int(meetingId))
        d = json.loads(model.RestGet(TouchpointApiUrl + "?" + query, {}))
        inv = d.get("involvement") or {}
        result["involvementUrl"] = inv.get("canonical_url") or d.get("canonical_url")
        result["involvementTitle"] = inv.get("title")
        meeting = d.get("meeting")
        if meeting:
            result["url"] = meeting.get("canonical_url")
            result["title"] = meeting.get("title")
            if meeting.get("start_datetime"):
                result["when"] = FormatWhen(meeting["start_datetime"])
        elif d.get("canonical_url"):
            result["url"] = d["canonical_url"]
            result["title"] = (d.get("involvement") or {}).get("title")
    except Exception:
        pass
    _siteCache[key] = result
    return result


def TemplateData(fam, demoLabels, talked, senderName):
    demo = model.DynamicData()
    for label, key in DemoTemplateKeys.items():
        setattr(demo, key, label in demoLabels)
    demo.Kids = any(l in demoLabels for l in ("Children (Preschool-aged)", "Children (Elementary-aged)", "Youth (Grades 6-12)"))
    links = model.DynamicData()
    for k, v in Links.items():
        if not v.get("url"):
            continue
        item = model.DynamicData()
        item.url = v["url"]
        item.name = v.get("name", "")
        setattr(links, k, item)
    if "College" in demoLabels:
        rows = list(q.QuerySql("SELECT OrganizationName FROM Organizations WHERE OrganizationId = {0} AND OrganizationStatusId = {1}".format(
            CollegeClassOrgId, OrgActiveStatusId)))
        info = SiteInfo(involvementId=CollegeClassOrgId)
        url = info.get("involvementUrl") or CollegeClassUrl
        if rows and url:
            item = model.DynamicData()
            item.url = url
            item.name = info.get("involvementTitle") or rows[0].OrganizationName
            links.college = item
    sender = model.DynamicData()
    sender.name = senderName
    intro = model.DynamicData()
    introInfo = SiteInfo(involvementId=IntroInvolvementId)
    intro.name = InviteClass["name"]
    intro.url = introInfo.get("url") or InviteClass["url"]
    intro.when = introInfo.get("when") or InviteClass["when"]
    data = model.DynamicData()
    data.greeting = ", ".join(p["first"] for p in fam["people"])
    data.talked = bool(talked)
    data.demo = demo
    data.sender = sender
    data.intro = intro
    data.links = links
    return data


def RenderWelcome(fam, demoLabels, talked, senderName):
    """The welcome message body for one family, from the Handlebars email template."""
    source = model.Content(WelcomeTemplateName)
    html = model.RenderTemplate(source, TemplateData(fam, demoLabels, talked, senderName))
    return re.sub(r"(?is)<title>.*?</title>", "", html).strip()


def PersonName(peopleId):
    p = model.GetPerson(peopleId) if peopleId else None
    return p.Name if p is not None else ""


# ==================== Monday noon: email the volunteers ====================

def RunMondayNoon():
    state = LoadState()
    families = GetPendingVisitors(state)
    if len(families) == 0:
        print("No pending visitors.")
        return

    items = ""
    for fam in sorted(families.values(), key=lambda f: FamilyLabel(f)):
        items += "<li>{}</li>".format(esc(FamilyLabel(fam)))
    list_html = "<ul>{}</ul>".format(items)

    volunteers = GetScheduledVolunteers()
    if not EmailsEnabled:
        print("Emails disabled. Would email {} volunteers about {} families.".format(len(list(volunteers)), len(families)))
        return

    for v in volunteers:
        link = "{}?v=volmark".format(PageUrl)
        body = (
            "<p>Hi {name},</p>"
            "<p>Thank you for serving this past Sunday! These new visitors filled out welcome cards:</p>"
            "{list}"
            "<p>If you had a conversation with any of them, please let us know. You can also add a bit about "
            "them and personalize the welcome message they'll receive tomorrow. If you don't mark anyone, they'll "
            "get our standard welcome.</p>"
            "<p><a href=\"{link}\">Tell us who you talked to</a></p>"
            "<p>Thank you,<br/>Tenth Church Administration</p>"
        ).format(name=esc(v.NickName or v.FirstName), list=list_html, link=link)
        model.Email(str(v.PeopleId), QueuedByPeopleId, AdminFromAddress, AdminFromName,
                    "New Visitors This Week - Who Did You Talk To?", body)

    SaveState(state)
    print("Emailed {} volunteers about {} families.".format(len(volunteers), len(families)))


# ==================== Volunteer page ====================

def FamilyDemographics(familyIds):
    """Demographic labels already recorded on each family (ticked on the kiosk form or by a volunteer):
    {familyId (str): [label, ...]}, in display order."""
    if not familyIds:
        return {}
    labelByCode = dict((c, l) for l, c in DemographicCodes.items())
    rows = q.QuerySql("""
        SELECT FamilyId, Field FROM FamilyExtra
        WHERE FamilyId IN ({0}) AND Field LIKE '{1}:%' AND BitValue = 1
    """.format(",".join(str(int(f)) for f in familyIds), sqlq(DemographicsEvPrefix)))
    found = {}
    for r in rows:
        label = labelByCode.get(r.Field.split(":", 1)[1])
        if label:
            found.setdefault(str(r.FamilyId), set()).add(label)
    return dict((f, [l for l in Demographics if l in labels]) for f, labels in found.items())


def FamilyNoteId(fam):
    """The newest Welcome note written for anyone on this card, or None."""
    ids = ",".join(str(int(p["peopleId"])) for p in fam["people"])
    kws = KeywordIdsForCodes([NoteKeywordCode])
    if not kws:
        return None
    rows = list(q.QuerySql("""
        SELECT TOP 1 tn.TaskNoteId FROM TaskNote tn
        JOIN TaskNoteKeyword k ON k.TaskNoteId = tn.TaskNoteId
        WHERE tn.AboutPersonId IN ({0}) AND k.KeywordId IN ({1})
        ORDER BY tn.CreatedDate DESC
    """.format(ids, ",".join(str(int(k)) for k in kws))))
    return rows[0].TaskNoteId if rows else None


def NoteInteractionText(noteId):
    try:
        for qu in model.GetExtraQuestions(noteId):
            if (qu.name or "").strip().lower() == QNameNotes.lower():
                return qu.response or ""
    except Exception:
        pass
    return ""


def VolunteerNames(peopleIds):
    if not peopleIds:
        return {}
    rows = q.QuerySql("SELECT PeopleId, NickName, FirstName, LastName FROM People WHERE PeopleId IN ({0})".format(
        ",".join(str(int(i)) for i in peopleIds)))
    return dict((str(r.PeopleId), "{} {}".format(r.NickName or r.FirstName or "", r.LastName or "").strip()) for r in rows)


def RenderVolunteerPage(state, volunteerId):
    families = GetPendingVisitors(state)
    recorded = FamilyDemographics([f["familyId"] for f in families.values()])
    mine = {}
    others = {}
    otherIds = set()
    for famId, byVol in state["marks"].items():
        if str(volunteerId) in byVol:
            mine[famId] = byVol[str(volunteerId)]
        ids = [v for v, mark in byVol.items() if v != str(volunteerId) and mark.get("talked")]
        if ids:
            others[famId] = ids
            otherIds.update(ids)
    names = VolunteerNames(list(otherIds))
    others = dict((f, [names.get(i, "another volunteer") for i in ids]) for f, ids in others.items())
    othersEdited = {}
    for famId, byVol in state["marks"].items():
        for v, mark in byVol.items():
            if v != str(volunteerId) and mark.get("talked") and mark.get("edited"):
                othersEdited.setdefault(famId, []).append(names.get(v, "another volunteer"))
    # Anything already recorded for the family (e.g. ticked on the card) starts out checked here too.
    for famId in set(recorded.keys()) & set(f for f in families.keys()):
        m = mine.setdefault(famId, {})
        m["demo"] = [l for l in Demographics if l in set(m.get("demo", [])) | set(recorded[famId])]

    # The note's "Interaction Notes" (from the card, or saved earlier here) starts the notes box.
    for fam in families.values():
        fid = str(fam["familyId"])
        m = mine.setdefault(fid, {})
        if "notes" not in m:
            try:
                nid = FamilyNoteId(fam)
                m["notes"] = NoteInteractionText(nid) if nid else ""
            except Exception:
                m["notes"] = ""

    page_data = {
        "action": "/PyScriptForm/{}".format(model.ScriptName),
        "demographics": Demographics,
        "families": [
            {"id": f["familyId"], "label": FamilyLabel(f),
             "combined": any(p["combined"] for p in f["people"])}
            for f in sorted(families.values(), key=lambda f: FamilyLabel(f))
        ],
        "mine": mine,
        "others": others,
        "othersEdited": othersEdited,
    }

    print("""<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Welcome Card - Who did you talk to?</title>
<style>
 body{font-family:Arial,sans-serif;margin:0;padding:16px;background:#f5f5f5}
 .wrap{max-width:760px;margin:0 auto;background:#fff;padding:20px;border-radius:8px}
 .fam{border:1px solid #ddd;border-radius:6px;padding:12px;margin:10px 0}
 .fam label.hd{font-weight:bold;font-size:1.05em;display:block}
 .more{display:none;margin-top:10px}
 .fam.on .more{display:block}
 .demo .q{margin:0 0 4px}
 .demo .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:4px 16px;margin-bottom:10px}
 .demo .grid label{font-weight:normal;margin:0}
 .others{color:#555;font-size:.9em;margin-top:2px}
 .pv{border:1px solid #ccc;border-radius:4px;padding:10px;margin:4px 0;background:#fff;min-height:60px}
 .pv.auto{background:#f1f1f1;color:#777;cursor:pointer}
 .revert{margin-top:4px;border:1px solid #bbb;background:#fff;border-radius:4px;padding:3px 10px}
 .note{color:#777;font-size:.9em}
 .st{color:#2a7;font-size:.85em;margin-left:8px}
</style></head><body><div class="wrap">
<h1>Who did you talk to?</h1>
<p>Check anyone you had a conversation with. Everything saves as you go.</p>
<div id="list"></div>
<script>
var D = """ + json_for_script(page_data) + """;
function post(fam, el) {
  var m = D.mine[fam.id] || {};
  var body = new URLSearchParams({familyId: fam.id,
    talked: m.talked ? '1' : '0', fromMe: m.fromMe ? '1' : '0',
    edited: m.edited ? '1' : '0', body: m.edited ? btoa(unescape(encodeURIComponent(m.body || ''))) : '',
    demo: (m.demo || []).join('|'), interactionNotes: m.notes || ''});
  var st = el.querySelector('.st'); st.textContent = 'Saving...';
  fetch(D.action + '?v=save', {method: 'POST', body: body})
    .then(function (r) { return r.text(); })
    .then(function (t) {
      t = t.trim();
      st.textContent = t === 'OK' ? 'Saved' : t.indexOf('OK') === 0 ? 'Saved, but part of it was not recorded' : 'Not saved - try reloading';
    });
}
function loadEditor(cb) {
  if (window.CKEDITOR) { cb(); return; }
  var s = document.createElement('script'); s.src = 'https://cdn.ckeditor.com/4.17.2/full/ckeditor.js';
  s.onload = cb; document.head.appendChild(s);
}
function build(fam) {
  var m = D.mine[fam.id] = D.mine[fam.id] || {};
  var d = document.createElement('div'); d.className = 'fam' + (m.talked ? ' on' : '');
  var h = document.createElement('label'); h.className = 'hd';
  var cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = !!m.talked;
  h.appendChild(cb); h.appendChild(document.createTextNode(' ' + fam.label));
  var st = document.createElement('span'); st.className = 'st'; h.appendChild(st);
  d.appendChild(h);
  var oth = D.others[fam.id];
  if (oth && oth.length) {
    var o = document.createElement('div'); o.className = 'others';
    o.textContent = 'Also spoken with by ' + oth.join(', ');
    d.appendChild(o);
  }
  var oe = D.othersEdited[fam.id];
  if (oe && oe.length) {
    var o2 = document.createElement('div'); o2.className = 'others';
    o2.textContent = oe.join(', ') + ' edited the message. Whoever edits it last sends it.';
    d.appendChild(o2);
  }
  if (fam.combined) {
    var n = document.createElement('div'); n.className = 'note';
    n.textContent = 'This card may list more than one person.'; d.appendChild(n);
  }
  var more = document.createElement('div'); more.className = 'more';
  var demo = document.createElement('div'); demo.className = 'demo';
  var dq = document.createElement('div'); dq.className = 'q';
  dq.textContent = "Which do you reasonably think apply to this family? If unsure, don't check.";
  demo.appendChild(dq);
  var grid = document.createElement('div'); grid.className = 'grid'; demo.appendChild(grid);
  var pv = document.createElement('div'); pv.className = 'pv';
  var revert = document.createElement('button'); revert.type = 'button'; revert.className = 'revert';
  revert.textContent = 'Revert to the automatic message';
  var fm = document.createElement('label'); var fc = document.createElement('input'); fc.type = 'checkbox';
  fc.checked = !!m.fromMe;

  var previewCtl = null;
  function refresh() {
    if (previewCtl) { previewCtl.abort(); previewCtl = null; }   // a newer request replaces any still in flight
    if (m.edited) return;
    var body = new URLSearchParams({familyId: fam.id, talked: m.talked ? '1' : '0',
      fromMe: m.fromMe ? '1' : '0', demo: (m.demo || []).join('|')});
    var ctl = previewCtl = new AbortController();
    fetch(D.action + '?v=preview', {method: 'POST', body: body, signal: ctl.signal})
      .then(function (r) { return r.text(); })
      .then(function (t) { if (!m.edited && previewCtl === ctl) pv.innerHTML = t; })
      .catch(function (e) { if (e.name !== 'AbortError') throw e; });
  }
  var ed = null;
  function startEditor() {
    // the same HTML editor (CKEditor 4) the Email Templates page uses, loaded only when someone edits
    loadEditor(function () {
      if (ed || !m.edited) return;
      pv.contentEditable = 'true';
      ed = CKEDITOR.inline(pv, {allowedContent: true, autoParagraph: false});
      ed.on('blur', function () { if (m.edited && ed) { m.body = ed.getData(); post(fam, d); } });
      ed.on('instanceReady', function () { ed.focus(); });
    });
  }
  function stopEditor() {
    if (ed) { ed.destroy(); ed = null; }
    pv.contentEditable = 'false';
  }
  function showMode() {
    pv.className = 'pv' + (m.edited ? '' : ' auto');
    revert.style.display = m.edited ? '' : 'none';
    fc.disabled = !!m.edited;
    if (m.edited) { if (previewCtl) { previewCtl.abort(); previewCtl = null; } fc.checked = true; m.fromMe = true; startEditor(); } else { stopEditor(); }
  }
  function changed() { refresh(); post(fam, d); }

  D.demographics.forEach(function (name) {
    var l = document.createElement('label'); var c = document.createElement('input'); c.type = 'checkbox';
    c.checked = (m.demo || []).indexOf(name) >= 0;
    c.onchange = function () {
      m.demo = D.demographics.filter(function (x, i) { return grid.querySelectorAll('input')[i].checked; });
      changed();
    };
    l.appendChild(c); l.appendChild(document.createTextNode(' ' + name)); grid.appendChild(l);
  });
  more.appendChild(demo);
  var nq = document.createElement('div'); nq.className = 'q'; nq.textContent = 'Notes from the interaction';
  var ta = document.createElement('textarea'); ta.rows = 3; ta.style.cssText = 'width:100%;box-sizing:border-box;margin-bottom:10px';
  ta.value = m.notes || '';
  var nt = null;
  ta.oninput = function () { m.notes = ta.value; clearTimeout(nt); nt = setTimeout(function () { post(fam, d); }, 800); };
  ta.onblur = function () { clearTimeout(nt); post(fam, d); };
  more.appendChild(nq); more.appendChild(ta);
  fc.onchange = function () { m.fromMe = fc.checked; changed(); };
  fm.appendChild(fc); fm.appendChild(document.createTextNode(' Send the welcome email from me'));
  more.appendChild(fm);

  var lbl = document.createElement('div'); lbl.className = 'q'; lbl.style.marginTop = '10px';
  lbl.textContent = 'Welcome email preview';
  more.appendChild(lbl); more.appendChild(pv); more.appendChild(revert);
  if (m.edited) { pv.innerHTML = m.body || ''; }
  showMode(); if (!m.edited) refresh();

  pv.onclick = function () {
    if (m.edited) return;
    swal({
      title: 'Edit this message?',
      text: 'If you edit the message, it will no longer update automatically when you change the checkboxes, and it will be sent from you.',
      type: 'warning', showCancelButton: true, confirmButtonText: 'Edit the message'
    }, function (ok) {
      if (!ok) return;
      m.edited = true; m.body = pv.innerHTML; showMode(); post(fam, d);
    });
  };
  revert.onclick = function () {
    m.edited = false; m.body = ''; showMode(); refresh(); post(fam, d);
  };
  d.appendChild(more);
  cb.onchange = function () { m.talked = cb.checked; d.className = 'fam' + (cb.checked ? ' on' : ''); changed(); };
  return d;
}
var list = document.getElementById('list');
if (!D.families.length) { list.textContent = 'No new visitors to review.'; }
D.families.forEach(function (f) { list.appendChild(build(f)); });
</script></div></body></html>""")


def StoreDemographics(fam, labels):
    """Tick the volunteer's demographics on the family's "Demographics" checkbox-list extra value.  Only ever
    adds: values entered through the kiosk form, or by other volunteers, are left alone."""
    # AddExtraValueBoolFamily(query, name, bool) applies to the family of whoever the query returns.
    anyone = fam["people"][0]["peopleId"]
    for label in labels:
        model.AddExtraValueBoolFamily(anyone, "{}:{}".format(DemographicsEvPrefix, DemographicCodes[label]), True)


def SaveMark(state, volunteerId):
    famId = str(Data.familyId)
    pending = GetPendingVisitors(state)
    if famId not in pending:
        print("Unknown family")
        return

    allowed = set(Demographics)
    demo = [d for d in (Data.demo or "").split("|") if d in allowed]
    byVol = state["marks"].setdefault(famId, {})
    existing = byVol.get(str(volunteerId), {})
    edited = Data.edited == "1"
    body = CleanHtml(DecodeBody(Data.body)) if edited else ""
    mark = {
        "talked": Data.talked == "1",
        # editing the message means it is sent from this volunteer
        "fromMe": True if edited else Data.fromMe == "1",
        "demo": demo,
        "edited": edited,
        "body": body,
    }
    if edited:
        mark["editedAt"] = existing.get("editedAt") if existing.get("body") == body and existing.get("editedAt") \
            else datetime.now().isoformat()
    notes = (Data.interactionNotes or "")[:4000]
    mark["notes"] = notes
    byVol[str(volunteerId)] = mark
    SaveState(state)

    problems = []
    # Interaction notes also go on the family's Welcome note, where the card's own notes live.
    try:
        nid = FamilyNoteId(pending[famId])
        if nid and notes != NoteInteractionText(nid):
            StoreNoteAnswers(nid, {QNameNotes: notes})
    except Exception as e:
        problems.append("notes kept here, not on the note: {}".format(e))

    # The mark itself is saved either way; a failed extra value write is reported, not fatal.
    try:
        StoreDemographics(pending[famId], demo)
    except Exception as e:
        problems.append("demographics not stored: {}".format(e))
    print("OK ({})".format("; ".join(problems)) if problems else "OK")


def PreviewMessage(state, volunteerId):
    """HTML of the automatically generated message for the family, with the demographics currently ticked."""
    famId = str(Data.familyId)
    pending = GetPendingVisitors(state)
    if famId not in pending:
        print("Unknown family")
        return
    allowed = set(Demographics)
    demo = [d for d in (Data.demo or "").split("|") if d in allowed]
    # the sender's name only matters if the volunteer is sending it; otherwise it is the preacher's
    senderId = volunteerId if Data.fromMe == "1" else GetPreacherPeopleId()
    senderName = PersonName(senderId) or "Tenth Presbyterian Church"
    print(RenderWelcome(pending[famId], demo, Data.talked == "1", senderName))


# ==================== Tuesday morning: email the visitors ====================

def VisitorAttendedIntro(peopleId):
    if not IntroOrgId:
        return False
    rows = q.QuerySql("""
        SELECT TOP 1 1 AS x FROM Attend
        WHERE PeopleId = {0} AND OrganizationId = {1} AND AttendanceFlag = 1
          AND MeetingDate >= DATEADD(day, -7, GETDATE())
    """.format(peopleId, IntroOrgId))
    return len(list(rows)) > 0


def PickSender(fam, state):
    """Returns (peopleId, talked, editedBody).  Whoever edited the message last sends it, with their version.
    Otherwise it comes from a volunteer who opted in, otherwise from the preacher."""
    talked = False
    sender = None
    edited = None   # (editedAt, volunteerId, body)
    for volId, mark in state["marks"].get(str(fam["familyId"]), {}).items():
        if mark.get("talked"):
            talked = True
            if mark.get("fromMe") and sender is None:
                sender = int(volId)
            if mark.get("edited") and mark.get("body"):
                if edited is None or mark.get("editedAt", "") > edited[0]:
                    edited = (mark.get("editedAt", ""), int(volId), mark["body"])
    if edited is not None:
        return edited[1], talked, edited[2]
    return (sender if sender is not None else GetPreacherPeopleId()), talked, None


def RunTuesdayMorning():
    state = LoadState()
    families = GetPendingVisitors(state)
    if len(families) == 0:
        print("No pending visitors.")
        return

    if not EmailsEnabled:
        print("Emails disabled. Would email {} families.".format(len(families)))
        return

    if not GetPreacherPeopleId():
        print("No default preacher configured; not sending.")
        return

    sentCount = 0
    for fam in families.values():
        recipients = [p for p in fam["people"] if p["email"] and not VisitorAttendedIntro(p["peopleId"])]
        if len(recipients) == 0:
            continue

        senderId, talked, editedBody = PickSender(fam, state)
        sender = model.GetPerson(senderId)
        if sender is None:
            continue

        if editedBody:
            body = editedBody
        else:
            demoLabels = set(FamilyDemographics([fam["familyId"]]).get(str(fam["familyId"]), []))
            for mark in state["marks"].get(str(fam["familyId"]), {}).values():
                demoLabels |= set(mark.get("demo", []))
            body = RenderWelcome(fam, demoLabels, talked, sender.Name)

        body = TagLinks(body, today())
        ids = ",".join(str(p["peopleId"]) for p in recipients)
        model.Email("PeopleIds = '{}'".format(ids), QueuedByPeopleId, ChurchFromAddress, sender.Name,
                    WelcomeSubject, body)
        for p in recipients:
            state["sent"][str(p["peopleId"])] = today().isoformat()
        sentCount += 1

    SaveState(state)
    print("Sent {} welcome emails.".format(sentCount))


# ==================== On enroll: runs when a card is submitted on OnlineReg/501 ====================

def AnswerValues(guid):
    """Every answer given to a multi-select question (keys that start with its id)."""
    values = []
    for key in model.Data.Keys():
        if key.startswith(guid):
            v = model.Data.GetValue(key)
            if v is not None and str(v).strip() != "":
                values.append(str(v).strip())
    return values


def RunOnEnroll():
    peopleId = int(model.Data.PeopleId)
    person = model.GetPerson(peopleId)

    volunteerTyped = str(model.Data[QuestionVolunteer] or "").strip()
    notes = str(model.Data[QuestionNotes] or "").strip()
    message = str(model.Data[QuestionMessage] or "").strip()
    messageType = str(model.Data[QuestionMessageType] or "").strip()
    shareAnswer = str(model.Data[QuestionShare] or "").strip() if messageType == "Prayer Request" else ""
    sources = AnswerValues(QuestionSource)
    demoLabels = [d for d in AnswerValues(QuestionDemographics) if d in DemographicCodes]

    # Family extra values: Source and Demographics checkbox lists, and the free text from "Other".
    other = []
    for s in sources:
        if s in SourceCodes:
            model.AddExtraValueBoolFamily(peopleId, "{}:{}".format(SourceEvPrefix, SourceCodes[s]), True)
        else:
            other.append(s)
    if other:
        model.AddExtraValueBoolFamily(peopleId, "{}:{}".format(SourceEvPrefix, SourceCodes["Other"]), True)
        model.AddExtraValueTextFamily(peopleId, SourceOtherEvName, "; ".join(other))
    for label in demoLabels:
        model.AddExtraValueBoolFamily(peopleId, "{}:{}".format(DemographicsEvPrefix, DemographicCodes[label]), True)

    # The volunteer who typed the card: match their name to the roster so the Tuesday email can come from them.
    volunteerId = MatchVolunteerName(volunteerTyped, GetScheduledVolunteers()) if volunteerTyped else None

    if volunteerId is not None:
        state = LoadState()
        byVol = state["marks"].setdefault(str(person.FamilyId), {})
        existing = byVol.get(str(volunteerId), {})
        byVol[str(volunteerId)] = {
            "talked": True,
            "fromMe": existing.get("fromMe", True),   # entering the card implies they met the visitor
            "message": existing.get("message", ""),
            "demo": sorted(set(existing.get("demo", [])) | set(demoLabels)),
        }
        SaveState(state)

    # One note per card.  The note text is only what the visitor wrote (question, comment, prayer request...);
    # everything else is stored as the keyword's questions.  The visitor's message type decides which extra
    # keywords (e.g. Prayer Request) the note also gets.
    keywordCodes = [NoteKeywordCode]
    if messageType in NoteKeywordCodesByType:
        keywordCodes.append(NoteKeywordCodesByType[messageType])
    keywordIds = KeywordIdsForCodes(keywordCodes)
    # the volunteer who entered the card (if matched to the roster) owns the note; otherwise the default owner
    noteOwnerId = volunteerId if volunteerId is not None else NoteOwnerPeopleId
    noteId = model.CreateTaskNote(noteOwnerId, peopleId, None, None, True, None, message or None, None,
                                  keywordIds if keywordIds else None, False)

    if messageType == "Facility Issue":
        HandleFacilityIssue(person, message, volunteerTyped, notes)

    noteText = notes
    if volunteerTyped and volunteerId is None:
        # no one on the roster matched, so there is no owner to set; keep what was typed with the notes
        noteText = "{}\nCard entered by: {} (not matched to the schedule)".format(notes, volunteerTyped).strip()
    answers = {
        QNameDemographics: demoLabels,
        QNameSource: [s for s in sources if s in SourceCodes],
        QNameSourceOther: "; ".join(other),
        QNameNotes: noteText,
        QNameMessageType: messageType,
        QNameShare: ShareOptionsByAnswer.get(shareAnswer, []),
    }
    try:
        StoreNoteAnswers(noteId, answers)
    except Exception as e:
        # WORKAROUND: TouchPoint's note-edit call throws when nobody is logged in (anonymous kiosk).  Keep the
        # answers and apply them the next time a staff member opens this script (see ApplyPendingAnswers).
        # Remove this once the TouchPoint bug is fixed.
        state = LoadState()
        state["pending"][str(noteId)] = {"answers": answers, "error": str(e)}
        SaveState(state)


def HandleFacilityIssue(person, message, volunteerTyped, notes):
    """Email the facilities team right away, and keep this card out of the follow-up process."""
    # not a visitor to welcome: remember it as handled so neither the Monday list nor the Tuesday email includes it
    state = LoadState()
    state["sent"][str(person.PeopleId)] = "facility-issue"
    SaveState(state)

    if not FacilitiesRecipientQuery:
        return
    body = (
        "<p>A facility issue was reported on a welcome card.</p>"
        "<p><b>Issue:</b><br/>{msg}</p>"
        "<p><b>Reported by:</b> {name}<br/>Email: {email}<br/>Phone: {phone}</p>"
        "{vol}{extra}"
    ).format(
        msg=esc(message or "(no description given)").replace("\n", "<br/>"),
        name=esc("{} {}".format(person.FirstName, person.LastName)),
        email=esc(person.EmailAddress or "none given"),
        phone=esc(person.CellPhone or "none given"),
        vol=("<p>Card entered by: {}</p>".format(esc(volunteerTyped)) if volunteerTyped else ""),
        extra=("<p>Notes: {}</p>".format(esc(notes).replace("\n", "<br/>")) if notes else ""),
    )
    model.Email(FacilitiesRecipientQuery, QueuedByPeopleId, ChurchFromAddress, FacilitiesFromName,
                "Facility Issue Reported", body)


def KeywordIdsForCodes(codes):
    ids = []
    for code in codes:
        # match the code, or the name (the Prayer Request keyword's code is "PR")
        for r in q.QuerySql("SELECT KeywordId FROM Keyword WHERE Code = '{0}' OR Description = '{0}'".format(sqlq(code))):
            ids.append(r.KeywordId)
    return ids


def sqlq(s):
    return str(s).replace("'", "''")


def StoreNoteAnswers(noteId, answers):
    """Save answers to the questions on the note's keywords, using TouchPoint's own note-edit call (Python has no
    SQL write access).  `answers` maps a question name to a string, or to a list of selected options for a
    checkbox question.  Questions that don't exist are skipped."""
    if not noteId:
        return
    lookup = dict((k.lower(), v) for k, v in answers.items())
    qs = list(model.GetExtraQuestions(noteId))
    for qu in qs:
        key = (qu.name or "").strip().lower()
        if key not in lookup:
            continue
        a = lookup[key]
        if qu.dataType in (3, 4):                       # single-line / multi-line text
            qu.response = str(a) if a else None
        elif qu.dataType == 5:                          # dropdown
            for o in qu.dropdownOptions:
                if (o.Text or "").strip().lower() == str(a or "").strip().lower():
                    qu.dropdownResponse = o
        elif qu.dataType == 7:                          # checkboxes
            chosen = [str(x).strip().lower() for x in a]
            for cb in qu.checkboxesList:
                on = (cb.name or "").strip().lower() in chosen
                cb.boolResponse = on
                cb.response = "True" if on else "False"

    vm = model.GetTaskNote(noteId)
    if vm is None:
        raise Exception("GetTaskNote found nothing for note {}".format(noteId))
    keywordIds = list(model.GetTaskNoteKeywordIds(noteId))
    vm.extraQuestions = qs
    if vm.IncomingKeywords is None or len(list(vm.IncomingKeywords)) == 0:
        import clr
        clr.AddReference("CmsData")
        from CmsData import TNDropdownList
        from System.Collections.Generic import List
        incoming = List[TNDropdownList]()
        for k in keywordIds:
            d = TNDropdownList()
            d.Value = k
            incoming.Add(d)
        vm.IncomingKeywords = incoming
    try:
        model.TaskNoteEdit(vm)
    finally:
        # the edit call replaces the note's keywords; make sure they are what they were
        model.SetTaskNoteKeywordIds(noteId, keywordIds)


def ApplyPendingAnswers():
    """Save note answers that couldn't be saved at submission time.  Needs a logged-in user, because
    TouchPoint's note-edit call does.  Returns (saved, still waiting)."""
    state = LoadState()
    saved = 0
    for noteId in list(state["pending"].keys()):
        try:
            StoreNoteAnswers(int(noteId), state["pending"][noteId]["answers"])
            del state["pending"][noteId]
            saved += 1
        except Exception as e:
            state["pending"][noteId]["error"] = str(e)
    SaveState(state)
    return saved, len(state["pending"])


# ==================== Routing ====================

def EnrollingOrgId():
    # the on-enroll hook supplies the org id (the placard script reads it as InvolvementId)
    for name in ("OrganizationId", "InvolvementId"):
        v = model.Data[name]
        if v not in (None, ""):
            try:
                return int(v)
            except (ValueError, TypeError):
                pass
    return 0


if EnrollingOrgId() == RegistrationOrgId and model.Data.PeopleId not in (None, ""):
    try:
        RunOnEnroll()
    except Exception as e:
        # never lose a registration over this; no email, just keep the last error in the state file
        try:
            state = LoadState()
            state["lastError"] = "{} {}".format(datetime.now().isoformat(), e)
            SaveState(state)
        except Exception:
            pass

elif Data.welcomeCardCaller == "MondayNoon":
    RunMondayNoon()

elif Data.welcomeCardCaller == "TuesdayMorning":
    RunTuesdayMorning()

elif Data.v == "applyanswers":
    if model.UserPeopleId > 0:
        saved, waiting = ApplyPendingAnswers()
        print("Saved answers for {} notes; {} still waiting.".format(saved, waiting))
    else:
        print("Please log in to TouchPoint first.")

elif Data.v == "volmark" or Data.v == "save" or Data.v == "preview":
    if model.UserPeopleId > 0:
        ApplyPendingAnswers()    # opportunistic: staff opening the volunteer page also clears the queue
    state = LoadState()
    volunteerId = VolunteerForRequest(state)
    if volunteerId is None:
        print("Please log in to TouchPoint, then use the link in your most recent email again.")
    elif Data.v == "save" and model.HttpMethod == "post":
        SaveMark(state, volunteerId)
    elif Data.v == "preview" and model.HttpMethod == "post":
        PreviewMessage(state, volunteerId)
    else:
        RenderVolunteerPage(state, volunteerId)

else:
    print("REDIRECT=https://my.tenth.org/")

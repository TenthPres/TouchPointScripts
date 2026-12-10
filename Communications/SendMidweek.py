import json
from random import randrange
from datetime import date
import re


emailData = []
pidList = []

# Randrange is to defeat caching.
websiteData = model.RestGet("https://www.tenth.org/midweekApi.php?json=1&cb={}".format(randrange(1000)), {}) # TODO someday add some kind of auth via header or get param.
websiteData = json.loads(websiteData)


# Finance Data
#financeReport = model.RunScript('BudgetSummary')
# financeReportB = model.CallScript('BudgetSummary')

financeReportA = """
<a href="https://www.tenth.org/give?ref=emailA">
<img src="https://www.tenth.org/touchpoint-api/report/py/BudgetSummaryChart/svg_png?v={}&bg=fafafa" style="width:100%" />
</a>

""".format(date.today().strftime("%m%d%y"))

authLinkDestination = "https://my.tenth.org/PyScript/WebExternal?dest=tts"

authLinkHtml = """
<div style="line-height:inherit" align="center"><a style="line-height:inherit; box-sizing:border-box; display:inline-block; text-decoration:none; text-align:center; color:#FFFFFF; background-color:#49917b; border-radius:4px; -webkit-border-radius:4px; -moz-border-radius:4px; width:auto; max-width:100%; word-break:break-word; word-wrap:break-word; font-size:14px" class="x_v-button" data-auth="NotApplicable" rel="noopener noreferrer" href="{0}" data-linkindex="3"><span style="display:block; padding:10px 20px; line-height:120%">{1}</span> </a></div>
"""



# Link tagging
# The template is read here and every qualifying link gets UTM parameters added, so whoever edits
# the template never has to add them. Only links to the hosts below are tagged; mailto:/tel:/anchors
# and anything containing a {replacement code} (unsubscribe, view-in-browser, etc.) are left alone.
TEMPLATE_NAME = "Midweek Template"
FALLBACK_SUBJECT = "Midweek Update"  # Used if the template's own title can't be read.
TAG_HOSTS = ("tenth.org", "www.tenth.org", "my.tenth.org")
UTM_SOURCE = "email"
UTM_MEDIUM = "email"
UTM_CAMPAIGN = "midweek-" + date.today().strftime("%Y-%m-%d")
UTM_CONTENT = "body"

hrefPattern = re.compile(r'''(href\s*=\s*)(["'])(.*?)\2''', re.IGNORECASE | re.DOTALL)
hostPattern = re.compile(r'^https?://([^/?#:]+)', re.IGNORECASE)


def tag_url(url):
    if "{" in url or "utm_" in url.lower():
        return url
    m = hostPattern.match(url)
    if not m or m.group(1).lower() not in TAG_HOSTS:
        return url
    fragment = ""
    if "#" in url:
        url, fragment = url.split("#", 1)
        fragment = "#" + fragment
    utm = "utm_source={}&amp;utm_medium={}&amp;utm_campaign={}&amp;utm_content={}".format(UTM_SOURCE, UTM_MEDIUM, UTM_CAMPAIGN, UTM_CONTENT)
    joiner = "&amp;" if "?" in url else "?"
    if url.endswith("?") or url.endswith("&") or url.endswith("&amp;"):
        joiner = ""
    return url + joiner + utm + fragment


def tag_links(html):
    return hrefPattern.sub(lambda m: m.group(1) + m.group(2) + tag_url(m.group(3)) + m.group(2), html)


def load_template():
    # Unlayer templates are stored as a JSON wrapper; the HTML is in rawHtml/html.
    body = model.Content(TEMPLATE_NAME)
    try:
        payload = json.loads(body)
        html = payload.get('rawHtml') or payload.get('html')
    except ValueError:
        html = body
    if not html:
        raise Exception("Could not read HTML from template '{}'".format(TEMPLATE_NAME))
    return html


sending = False
query = "PeopleIds = '12255'"

if Data.to == "self" and model.UserPeopleId is not None:
    query = "PeopleIds = '{}'".format(model.UserPeopleId)
    sending = True

if Data.to == "test":
    query = "PeopleIds = '12255,15620,30909,231'"
    sending = True

elif Data.to == "actual" or model.FromMorningBatch:
    query = "IsMemberOf( Org=62[Midweek Newsletter] ) = 1[True]"
    sending = True


if sending:

    for pid in q.QueryPeopleIds(query):

        # FOR EACH RECIPIENT:
        recipientData = model.DynamicData()
        recipientData.PeopleId = pid
        p = model.GetPerson(pid)
        recipientData.ThisWeek = websiteData['services']
        recipientData.Careers = websiteData['careers']
        recipientData.Classifieds = websiteData['classifieds']

        recipientData.Events = ""
        for e in websiteData['events']:
            recipientData.Events += e['content']

        if p.EmailAddress:
            recipientData.Events = model.EmailStr(recipientData.Events, pid)

        # if p.FamilyId % 3 == 1:
        #     recipientData.FinancialSummary = financeReportA
        # else:
        #     recipientData.FinancialSummary = financeReportB

        recipientData.FinancialSummary = financeReportA

        #recipientData.AuthLink = authLinkHtml.format(model.GetAuthenticatedUrl(pid, authLinkDestination, False), "Take the Survey")
        emailData.append(recipientData)
        pidList.append(pid)

    try:
        subject = model.TitleContent(TEMPLATE_NAME) or FALLBACK_SUBJECT
    except:
        subject = FALLBACK_SUBJECT

    # Same as EmailContentWithPythonData, but with the template HTML passed in after link tagging.
    model.EmailWithPythonData(query, 22029, "midweek@tenth.org", "Tenth Presbyterian Church", subject, tag_links(load_template()), emailData)

    print("REDIRECT=https://my.tenth.org/PyScript/SendMidweek")

else:
    print "<p><a href=\"?to=self\">Send test email to myself</a></p>"
    print "<p><a href=\"?to=test\">Send test email to comms</a></p>"
    print "<p><a href=\"?to=actual\">Send Real thing</a></p>"

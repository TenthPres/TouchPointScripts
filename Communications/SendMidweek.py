import json
from pprint import pprint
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

    model.EmailContentWithPythonData(query, 22029, "midweek@tenth.org", "Tenth Presbyterian Church", "Midweek Template", emailData)

    print("REDIRECT=https://my.tenth.org/PyScript/SendMidweek")

else:
    print "<p><a href=\"?to=self\">Send test email to myself</a></p>"
    print "<p><a href=\"?to=test\">Send test email to comms</a></p>"
    print "<p><a href=\"?to=actual\">Send Real thing</a></p>"

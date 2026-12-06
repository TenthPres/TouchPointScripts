# Children Roster -- a printable (letter, landscape) roster for an Involvement's Blue Toolbar.
# Print with the browser's normal print command; the CSS below handles page setup.
#
# Needs two Special Content > SQL scripts: "ChildrenRoster" and "ChildrenRosterParents".

# AttendType Ids (lookup.MemberType.AttendanceTypeId) treated as leaders / volunteers
LEADER_ATTEND_TYPES = (10, 20)  # 10 = Leader, 20 = Volunteer

model.Title = "Children Roster"


def esc(s):
    if s is None:
        return ""
    return unicode(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def declare(name, sqlType, value):
    """One properly escaped DECLARE statement. Every query below receives its variables this way
    (rather than as @p1/@p2 parameters, which QuerySql limits to two)."""
    if value is None:
        lit = "NULL"
    elif sqlType == "int":
        lit = str(int(value))
    elif sqlType == "datetime":
        lit = "CONVERT(datetime, '{}', 126)".format(value.ToString("yyyy-MM-ddTHH:mm:ss"))
    else:
        lit = "N'{}'".format(unicode(value).replace("'", "''"))
    return "DECLARE @{} {} = {};\n".format(name, sqlType, lit)


currentOrg = model.CurrentOrgId or Data.CurrentOrgId

print """
<style>
.roster { font-size: 11pt; }
.roster table { width: 100%; border-collapse: collapse; margin-bottom: 1em; }
.roster th, .roster td { border: none; padding: 4px 6px; vertical-align: top; }
.roster th { background: #000; color: #fff; text-align: left; }
.roster tr.alt td { background: #f0f0f0; }
.roster thead { display: table-header-group; }
.roster tr, .roster tbody.grp { page-break-inside: avoid; break-inside: avoid; }
.roster td.chk { width: 1.5em; text-align: center; }
.roster .box { display: inline-block; width: 14px; height: 14px; border: 2px solid #000; vertical-align: middle; }
.roster td.notes { width: 25%; }
.roster .child { font-weight: bold; white-space: nowrap; }
.roster .flag { background: #000; color: #fff; font-weight: bold; padding: 0 4px; margin-right: 4px; }
.roster .sub { font-size: 10pt; color: #333; margin-bottom: 1em; }
.roster table.leaders { width: auto; min-width: 30%; }

@page { size: letter landscape; margin: 0.4in; }
@media print {
    body * { visibility: hidden; }
    .roster, .roster * { visibility: visible; }
    .roster { position: absolute; left: 0; top: 0; width: 100%; font-size: 10pt; }
    .roster, .roster * { -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }
    /* Bootstrap's print stylesheet forces "* { background: transparent !important; color: #000 !important }",
       so these colors have to be re-asserted here, with !important and higher specificity. */
    .roster th { background: #000 !important; color: #fff !important; }
    .roster tr.alt td { background: #f0f0f0 !important; }
    .roster .flag { background: #000 !important; color: #fff !important; }
    .roster .box { border: 2px solid #000 !important; }
}
</style>
"""

print "<div class=\"roster\">"

if not currentOrg:
    print "<p>Please run this report from an Involvement's Blue Toolbar.</p></div>"
else:
    orgDecl = declare("OrgId", "int", currentOrg)

    org = q.QuerySqlTop1(orgDecl + "SELECT OrganizationName FROM Organizations WHERE OrganizationId = @OrgId")
    # The next meeting *to end*: a meeting that is underway right now still counts.
    # (No end time = zero-length, so it ends the moment it starts.) "Now" is in the church's local time zone,
    # since meeting times are stored as local times.
    nextMtg = q.QuerySqlTop1(orgDecl + """
        DECLARE @LocalTimeZone NVARCHAR(MAX) = (SELECT s.Setting FROM dbo.Setting s WHERE s.Id = 'LocalTimeZone');
        DECLARE @Now datetime = CONVERT(DATETIME, SYSDATETIMEOFFSET() AT TIME ZONE @LocalTimeZone);
        SELECT TOP 1 MeetingDate, MeetingEnd FROM Meetings
        WHERE OrganizationId = @OrgId AND Canceled = 0 AND COALESCE(MeetingEnd, MeetingDate) >= @Now
        ORDER BY COALESCE(MeetingEnd, MeetingDate), MeetingDate""")

    mStart = mEnd = None
    if nextMtg is not None:
        mStart = nextMtg.MeetingDate
        mEnd = nextMtg.MeetingEnd if nextMtg.MeetingEnd is not None else mStart  # no end time = 0 minutes

    print "<h2 style=\"margin:0\">Children Roster: {}</h2>".format(esc(org.OrganizationName if org else ""))
    if nextMtg is not None:
        when = mStart.ToString("dddd, MMMM d, h:mm tt")
        if mEnd > mStart:
            when += " &ndash; " + mEnd.ToString("h:mm tt")
        print "<div class=\"sub\">Next meeting: {}</div>".format(when)
    else:
        print "<div class=\"sub\">No upcoming meeting scheduled, so parent locations are not shown.</div>"

    # Only people in the current Blue Toolbar selection
    selected = set()
    for bp in q.BlueToolbarReport():
        selected.add(bp.PeopleId)

    children = []
    leaders = []
    for r in q.QuerySql(orgDecl + model.SqlContent("ChildrenRoster")):
        if r.PeopleId not in selected:
            continue
        if r.AttendanceTypeId in LEADER_ATTEND_TYPES:
            leaders.append(r)
        else:
            children.append(r)

    print """<table>
<thead><tr>
<th></th><th>Child</th><th>Allergies / Special Needs</th><th>Parent(s)</th><th>Parent Location(s)</th><th>Notes</th>
</tr></thead>"""

    parentSql = (orgDecl
                 + declare("MeetingStart", "datetime", mStart)
                 + declare("MeetingEnd", "datetime", mEnd))
    parentBody = model.SqlContent("ChildrenRosterParents")
    for idx, c in enumerate(children):
        # Marker letters, joined together, then the allergy text
        flags = ""
        allergy = (c.MedicalDescription or "").strip()
        if allergy:
            flags += "A"
        if c.CustodyIssue:
            flags += "C"
        if c.OkTransport:
            flags += "T"
        needs = ""
        if flags:
            needs += "<span class=\"flag\">{}</span>".format(flags)
        needs += esc(allergy)

        parents = []
        if c.FamilyId:
            parents = list(q.QuerySql(parentSql + declare("FamilyId", "int", c.FamilyId) + parentBody))

        # One table row per parent, so wrapped names or locations can't push parents out of line with each other.
        # The child's own cells span all of that child's rows. Zebra striping is a manual class (every other child),
        # since an nth-child rule would stripe the individual parent rows.
        rowCount = max(1, len(parents))
        span = " rowspan=\"{}\"".format(rowCount)
        cls = " class=\"alt\"" if idx % 2 == 1 else ""

        print "<tbody class=\"grp\">"
        for i in range(rowCount):
            pr = parents[i] if i < len(parents) else None
            row = "<tr{}>".format(cls)
            if i == 0:
                row += "<td class=\"chk\"{}><span class=\"box\"></span></td>".format(span)
                row += "<td class=\"child\"{}>{} {}</td>".format(span, esc(c.FirstName), esc(c.LastName))
                row += "<td{}>{}</td>".format(span, needs)
            row += "<td>{}</td>".format("{} {}".format(esc(pr.FirstName), esc(pr.LastName)) if pr else "&nbsp;")
            row += "<td>{}</td>".format(esc(pr.Location) if pr and pr.Location else "&nbsp;")
            if i == 0:
                row += "<td class=\"notes\"{}>&nbsp;</td>".format(span)
            row += "</tr>"
            print row
        print "</tbody>"

    print "</table>"

    print "<h3>Leaders &amp; Volunteers</h3>"
    print "<table class=\"leaders\">"
    for idx, l in enumerate(leaders):
        print "<tr{}><td class=\"chk\"><span class=\"box\"></span></td><td class=\"child\">{} {}</td></tr>".format(
            " class=\"alt\"" if idx % 2 == 1 else "", esc(l.FirstName), esc(l.LastName))
    print "</table>"

    print "</div>"

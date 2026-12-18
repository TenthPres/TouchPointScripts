global model, q, Data

# KPIs dashboard.
#
# URL parameters:
#   range = month | quarter | year   (default: quarter)
#   asof  = YYYY-MM-DD               (default: today; picks which period is "current")
#   trend = 0                        (skip the sparklines; they cost ~3 extra queries per stat)
#
# Each statistic is a Stat object (see the schema below).  To add a statistic, append a Stat to the right
# section in SECTIONS.  Nothing else needs to change.

import datetime

RANGES = [("month", "This month", 1), ("quarter", "This quarter", 3), ("year", "This year", 12)]
TREND_PERIODS = 6


# ---------------------------------------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------------------------------------
class Stat(object):
    """
    name     HTML label shown to the user.
    run      function(start, end) -> number.  start/end are 'YYYY-MM-DD' strings; the range is start <= x < end.
             None means "not built yet" and is displayed as TBD.
    good     'up'      an increase is good (green), a decrease is bad (red)
             'down'    a decrease is good, an increase is bad
             'neutral' never colored; for stats where more or less isn't better or worse
    since    'YYYY-MM-DD' or None.  Data is not reported for any period that starts before this date
             (shown as n/a), so comparisons are never made against partial or missing history.
    compare  False for point-in-time snapshots that have no history; the value is shown without comparisons.
    hide_zero  True to leave the stat out when the current period's value is 0 (for stats that only exist
             when there is data, like a baptism type nobody received).
    future   True to include dates after today.  By default the range is cut off at the end of today, so
             meetings that haven't happened yet (which have a count of 0) don't drag down medians.
    """

    def __init__(self, name, run, good="up", since=None, compare=True, hide_zero=False, future=False):
        self.name = name
        self.run = run
        self.good = good
        self.since = since
        self.compare = compare
        self.hide_zero = hide_zero
        self.future = future
        self._cache = {}

    def value(self, start, end):
        """Value for [start, end) or None if unavailable."""
        if not self.future:
            end = min(end, datetime.date.today() + datetime.timedelta(days=1))
        if self.run is None or start >= end or (self.since and start.isoformat() < self.since):
            return None
        key = (start, end)
        if key not in self._cache:
            self._cache[key] = self.run(start.isoformat(), end.isoformat())
        return self._cache[key]


# ---------------------------------------------------------------------------------------------------------
# Query helpers.  SQL templates use {0} for the start date and {1} for the (exclusive) end date.
# ---------------------------------------------------------------------------------------------------------
def sql_int(sql):
    return lambda s, e: q.QuerySqlInt(sql.format(s, e))


def search_count(search):
    return lambda s, e: q.QueryCount(search.format(s, e))


MEDIAN = """
SELECT DISTINCT CAST(ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY [Count]) OVER (), 0) AS INT) FROM #stat;
"""


def median_by_week(cond):
    """Median of the weekly sum of Sunday meeting counts, for meetings matching the SQL condition.
    Meetings that were canceled or didn't meet are left out; weeks with a total of 0 still count."""
    return sql_int("""
SELECT SUM(m.MaxCount) AS [Count] INTO #stat FROM Meetings m
WHERE {cond} AND m.MeetingDate >= '{{0}}' AND m.MeetingDate < '{{1}}' AND DATEPART(weekday, m.MeetingDate) = 1 AND m.DidNotMeet = 0 AND m.Canceled = 0
GROUP BY DATEPART(WEEK, m.MeetingDate), DATEPART(YEAR, m.MeetingDate);
""".format(cond=cond) + MEDIAN)


def median_by_day(cond, times=None):
    """Median of the daily sum of Sunday worship counts, optionally for only the given service times.
    Meetings that were canceled or didn't meet are left out; days with a total of 0 still count."""
    return sql_int("""
SELECT SUM(m.MaxCount) AS [Count] INTO #stat FROM Meetings m
JOIN DivOrg do ON m.OrganizationId = do.OrgId AND do.DivId = 11
WHERE {cond} AND m.MeetingDate >= '{{0}}' AND m.MeetingDate < '{{1}}' AND DATEPART(weekday, m.MeetingDate) = 1 AND m.DidNotMeet = 0 AND m.Canceled = 0
{time}
GROUP BY CONVERT(DATE, m.MeetingDate);
""".format(cond=cond, time="AND CAST(m.MeetingDate AS TIME) IN (%s)" % ", ".join("'%s'" % t for t in times) if times else "") + MEDIAN)


def in_divs(*ids):
    return "EXISTS (SELECT 1 FROM DivOrg do WHERE do.OrgId = m.OrganizationId AND do.DivId IN (%s))" % ",".join(str(i) for i in ids)


def in_orgs(*ids):
    return "m.OrganizationId IN (%s)" % ",".join(str(i) for i in ids)


def attended_div(div, extra=""):
    return sql_int("""
SELECT COUNT(DISTINCT a.PeopleId) FROM Attend a JOIN DivOrg do ON a.OrganizationId = do.OrgId AND do.DivId = %d
WHERE a.MeetingDate >= '{0}' AND a.MeetingDate < '{1}' AND %s
""" % (div, extra or "a.AttendanceFlag = 1"))


def attended_org(orgs):
    return sql_int("""
SELECT COUNT(DISTINCT a.PeopleId) FROM Attend a
WHERE a.AttendanceFlag = 1 AND a.OrganizationId IN (%s) AND a.MeetingDate >= '{0}' AND a.MeetingDate < '{1}'
""" % ",".join(str(i) for i in orgs))


def engaged(flag, lead_days=0, extra=""):
    """Communicant members with an engagement status flag at some point in the range."""
    return sql_int("""
SELECT COUNT(*) FROM (
    SELECT DISTINCT es.PeopleId FROM EngagementScore es JOIN EngagementScoreTag est ON es.Id = est.EngagementScoreId
    WHERE est.StatusFlagId = %d AND es.WeekDate >= DATEADD(DAY, %d, '{0}') AND es.WeekDate < '{1}'
) e JOIN People p ON e.PeopleId = p.PeopleId
WHERE p.MemberStatusId = 10 %s
""" % (flag, lead_days, extra))


SMALL_GROUP_MEMBERS = """
SELECT COUNT(DISTINCT p.PeopleId) FROM dbo.People p WHERE %s EXISTS (
    SELECT 1 FROM dbo.EnrollmentTransaction t1 INNER JOIN dbo.Organizations t2 ON t2.OrganizationId = t1.OrganizationId
    WHERE EXISTS (SELECT 1 FROM dbo.DivOrg t3 WHERE t3.DivId = 15 AND t3.OrgId = t2.OrganizationId)
      AND COALESCE(t1.NextTranChangeDate, GETDATE()) >= '{0} 00:00:00' AND COALESCE(t1.Pending, 0) <> 1
      AND t1.MemberTypeId <> 311 AND t1.TransactionDate <= '{1} 23:59:59' AND NOT (t1.TransactionStatus = 1)
      AND t1.TransactionTypeId <= 3 AND t1.PeopleId = p.PeopleId
)
"""

# ---------------------------------------------------------------------------------------------------------
# The statistics
# ---------------------------------------------------------------------------------------------------------
# The evening service moved from 18:30 to 17:30, so the 17:30 stat covers both.
SERVICE_TIMES = [("09", ["09:00:00"]), ("11", ["11:00:00"]), ("14", ["14:00:00"]), ("17:30", ["17:30:00", "18:30:00"])]
WORSHIP_ORGS = in_orgs(65, 66, 67)

# Statistics that appear in more than one section are defined once, so their queries only run once.
service_times = [Stat("Median Worship Attendance " + lbl, median_by_day(WORSHIP_ORGS, t), hide_zero=True) for lbl, t in SERVICE_TIMES]
worship_total = Stat("Median Total Sunday Worship Attendance", median_by_day(WORSHIP_ORGS))
membership_class = Stat("Membership class registrations", sql_int("""
SELECT COUNT(DISTINCT t1.PeopleId) FROM dbo.EnrollmentTransaction t1
WHERE t1.OrganizationId = 110 AND t1.EnrollmentDate >= '{0}' AND t1.EnrollmentDate < '{1}' AND t1.TransactionTypeId = 1"""))
membership_adds = Stat("Membership Additions", sql_int("SELECT COUNT(DISTINCT PeopleId) FROM People WHERE JoinDate >= '{0}' AND JoinDate < '{1}'"))
adult_bible_school = Stat("Median Adult Bible School participation", median_by_week(in_divs(21)))
welcome_cards = Stat("Welcome Cards", sql_int("""
SELECT COUNT(DISTINCT tn.AboutPersonId) FROM TaskNoteKeyword tnk JOIN TaskNote tn ON tnk.TaskNoteId = tn.TaskNoteId
WHERE tnk.KeywordId = 66 AND tn.CreatedDate >= '{0}' AND tn.CreatedDate < '{1}'"""))

baptisms = []
for r in q.QuerySql("SELECT Id, Description FROM lookup.BaptismType"):
    baptisms.append(Stat("%s Baptism" % r.Description, sql_int(
        "SELECT COUNT(*) FROM People p WHERE p.BaptismTypeId = %d AND p.BaptismDate >= '{0}' AND p.BaptismDate < '{1}'" % r.Id), hide_zero=True))
baptisms.append(Stat("Total Baptisms", sql_int("SELECT COUNT(*) FROM People p WHERE p.BaptismDate >= '{0}' AND p.BaptismDate < '{1}'")))

SECTIONS = [
    ("KPIs", [
        worship_total,
        Stat("Total Worship-Related Volunteers (named)", attended_div(51, "(a.AttendanceFlag = 1 OR a.Commitment IN (1, 99))")),
        Stat("Intro to Tenth Class Attendance (named)", sql_int("""
SELECT COUNT(DISTINCT a.PeopleId) FROM Attend a WHERE a.OrganizationId = 508 AND a.MeetingDate >= '{0}' AND a.MeetingDate < '{1}'""")),
        membership_class,
        membership_adds,
        Stat("Member of small group (Communicants only)", sql_int(SMALL_GROUP_MEMBERS % "p.MemberStatusId = 10 AND")),
        Stat("Median Nursery Sunday Attendance", median_by_week(in_divs(20))),
        Stat("Median CBS Sunday Attendance", median_by_week(in_divs(19))),
        Stat("Median Youth Sunday Attendance", median_by_week(in_divs(17))),
        Stat("Median TCF Bible School Attendance", median_by_week(in_orgs(391, 89))),
        adult_bible_school,
        Stat("20s-30s Communicant Members who &quot;belong&quot;", engaged(241, 45, "AND p.Age > 20 AND p.Age < 40")),
        # Counts people as they are today, so there is nothing to compare against.
        Stat("20s-30s Communicant Members", sql_int("SELECT COUNT(*) FROM People p WHERE p.MemberStatusId = 10 AND p.Age > 20 AND p.Age < 40"),
             compare=False),
        Stat("Attended Christianity Explored (named)", attended_div(50)),
        Stat("Attended Block Party", median_by_week(in_orgs(149))),
        Stat("Attended Christmas", sql_int("""
SELECT SUM(m.MaxCount) FROM Meetings m WHERE m.OrganizationId IN (140, 411) AND m.MeetingDate >= '{0}' AND m.MeetingDate < '{1}'""")),
        Stat("Attended Evangelism Conference (named)", attended_org([136])),
        Stat("Attended Global Conference (named)", attended_org([112, 423])),
        Stat("Members participating in Short Term Trip", search_count(
            "OrgMemberJoinedAsOf( Div=40[Short Term Trips], StartDate='{0}', EndDate='{1}' ) = 1[True]\nAND MemberStatusId = 10[Communicant Member]")),
    ]),
    ("Health Indicators", service_times + [worship_total] + baptisms + [
        welcome_cards,
        membership_class,
        membership_adds,
        # People with the Communicant Member (75942) or Non-Communicant Member (43817) flag in the last week
        # of engagement history within the period, i.e. membership as of the end of the period.
        Stat("Total Communicant and Non-Communicant Members", sql_int("""
SELECT COUNT(DISTINCT es.PeopleId) FROM EngagementScore es JOIN EngagementScoreTag est ON es.Id = est.EngagementScoreId
WHERE est.StatusFlagId IN (75942, 43817)
  AND es.WeekDate = (SELECT MAX(WeekDate) FROM EngagementScore WHERE WeekDate >= '{0}' AND WeekDate < '{1}')""")),
        Stat("Median Nursery/Children/Youth Sunday Attendance", median_by_week(in_divs(17, 19, 20))),
        adult_bible_school,
        Stat("Member of small group", sql_int(SMALL_GROUP_MEMBERS % "")),
        Stat("Attended small group (named)", attended_div(15)),
        Stat("Communicant Members who have served", engaged(730)),
        Stat("Communicant Members who have given", engaged(430, 93)),
        Stat("Median 9+11+2 Sunday Worship Attendance", median_by_day(in_orgs(65, 67))),
        Stat("Communicant Members who &quot;belong&quot;", engaged(241, 45)),
    ]),
    ("Operations", [
        Stat("Events", sql_int("""
SELECT COUNT(*) FROM Meetings m WHERE m.MeetingDate >= '{0}' AND m.MeetingDate < '{1}' AND m.DidNotMeet = 0 AND m.Canceled = 0"""),
             good="neutral", future=True),
    ]),
]


# ---------------------------------------------------------------------------------------------------------
# Periods
# ---------------------------------------------------------------------------------------------------------
def shift_months(d, months):
    n = d.year * 12 + d.month - 1 + months
    return datetime.date(n // 12, n % 12 + 1, 1)


def parse_date(s, default):
    try:
        return datetime.datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return default


range_key = Data.range if Data.range in ("month", "quarter", "year") else "quarter"
step = [r[2] for r in RANGES if r[0] == range_key][0]
today = datetime.date.today()
asof = parse_date(Data.asof, today)
cur_start = datetime.date(asof.year, 1 + ((asof.month - 1) // step) * step, 1)


def period(k=0, years_back=0):
    """The k-th period before the current one, optionally shifted back whole years.  Returns (start, end)."""
    s = shift_months(cur_start, -k * step - 12 * years_back)
    return s, shift_months(s, step)


def label(start, end):
    if step == 1:
        return start.strftime("%b %Y")
    if step == 3:
        return "Q%d %d" % ((start.month - 1) // 3 + 1, start.year)
    return str(start.year)


# ---------------------------------------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------------------------------------
def num(v):
    return "&mdash;" if v is None else "{:,}".format(v)


def change(stat, cur, base):
    """Returns (css class, arrow+percent html, plain percent text)."""
    if cur is None or base is None:
        return "flat", "n/a", "n/a"
    if base == 0:
        return ("flat", "new", "new") if cur != 0 else ("flat", "&mdash;", "0%")
    pct = (cur - base) * 100.0 / base
    text = "%+.1f%%" % pct
    if abs(pct) < 1 or stat.good == "neutral":
        tone = "flat"
    else:
        tone = "up" if (pct > 0) == (stat.good == "up") else "down"
    return tone, ("&#9650; " if pct > 0 else "&#9660; " if pct < 0 else "") + text.lstrip("+-"), text


def sparkline(vals):
    pts = [(i, v) for i, v in enumerate(vals) if v is not None]
    if len(pts) < 2:
        return ""
    lo, hi = min(v for i, v in pts), max(v for i, v in pts)
    span = float(hi - lo) or 1.0
    xy = " ".join("%.1f,%.1f" % (i * 200.0 / (len(vals) - 1) + 4, 28 - (v - lo) / span * 24) for i, v in pts)
    return '<svg viewBox="0 0 208 32" width="100%" preserveAspectRatio="none"><polyline points="' + xy + \
           '" fill="none" stroke="#1f4e79" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>'


model.Title = "KPIs"
show_yoy = step != 12  # for a year, "previous period" and "same period last year" are the same thing
prev_label = "vs " + label(*period(1))
yoy_label = "vs " + label(*period(0, 1))
want_trend = Data.trend != "0"

print("""<style>
.k a{padding:6px 12px;border:1px solid #ccd;text-decoration:none}.k a.on{background:#1f4e79;color:#fff}
.kg{display:grid;grid-template-columns:repeat(4,1fr);gap:15px}
@media(max-width:900px){.kg{grid-template-columns:repeat(2,1fr)}}
.kc{border:1px solid #dde;border-radius:8px;padding:15px 18px;min-height:200px;display:flex;flex-direction:column}.kc small{color:#667}
.kc svg{flex:1 1 32px;margin-top:.2em}
.kc b{display:block;font-size:26px}.kc div{display:flex;justify-content:space-between;font-size:12px}
.up,.down,.flat{border-radius:9px;padding:0 7px;font-weight:600}
.up{background:#e3f3ea;color:#176b40}.down{background:#fbe6e3;color:#a3231b}.flat{background:#eef0f4;color:#667}
</style>""")

print('<p class="k">')
for key, text, _ in RANGES:
    print('<a href="?range={0}&asof={1}"{2}>{3}</a>'.format(key, Data.asof, ' class="on"' if key == range_key else "", text))
cs, ce = period()
print('</p><p><b>{0}</b> ({1} to {2}); the current period may be incomplete.</p>'.format(
    label(cs, ce), cs.isoformat(), min(ce, today + datetime.timedelta(days=1)).isoformat()))

rows = []
for title, stats in SECTIONS:
    print("<h3>{0}</h3><div class=\"kg\">".format(title))
    rows.append("<tr><th colspan=\"6\" align=\"left\">{0}</th></tr>".format(title))
    for st in stats:
        name = st.name
        if st.hide_zero and not st.value(*period(0)):
            continue
        if st.run is None:
            print('<div class="kc"><small>{0}</small><b>TBD</b></div>'.format(name))
            rows.append("<tr><td>{0}</td><td>TBD</td><td></td><td></td><td></td><td></td></tr>".format(st.name))
            continue
        trend = [st.value(*period(k)) for k in range(TREND_PERIODS - 1, -1, -1)] if want_trend and st.compare else None
        cur = trend[-1] if trend else st.value(*period(0))
        if not st.compare:
            print('<div class="kc"><small>{0}</small><b>{1}</b><small>Snapshot of today; no history to compare</small></div>'.format(name, num(cur)))
            rows.append("<tr><td>{0}</td><td>{1}</td><td></td><td></td><td></td><td></td></tr>".format(st.name, num(cur)))
            continue
        prev = trend[-2] if trend else st.value(*period(1))
        yoy = st.value(*period(0, 1)) if show_yoy else None
        pc, pt, pp = change(st, cur, prev)
        html = '<div class="kc"><small>{0}</small><b>{1}</b><div><span>{2}: {3}</span><span class="{4}">{5}</span></div>'.format(
            name, num(cur), prev_label, num(prev), pc, pt)
        row = "<tr><td>{0}</td><td>{1}</td><td>{2}</td><td>{3}</td>".format(st.name, num(cur), num(prev), pp)
        if show_yoy:
            yc, yt, yp = change(st, cur, yoy)
            html += '<div><span>{0}: {1}</span><span class="{2}">{3}</span></div>'.format(yoy_label, num(yoy), yc, yt)
            row += "<td>{0}</td><td>{1}</td>".format(num(yoy), yp)
        else:
            row += "<td></td><td></td>"
        print(html + (sparkline(trend) if trend else "") + "</div>")
        rows.append(row + "</tr>")
    print("</div>")

print("<details><summary>Table view</summary><table border=\"1\" cellpadding=\"3\"><tr><th>Metric</th><th>{0}</th>"
      "<th>{1}</th><th>% change</th><th>{2}</th><th>% change</th></tr>{3}</table></details>".format(
          label(cs, ce), label(*period(1)), label(*period(0, 1)) if show_yoy else "", "".join(rows)))

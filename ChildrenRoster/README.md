# Children Roster

A Blue Toolbar report for an Involvement that prints a roster on letter-size landscape paper. Print it with the browser's normal print command; the page's CSS sets the paper size and hides the site chrome. The header row repeats on each page.

**Children** (everyone who is not a leader/volunteer) are listed with:
- a checkbox for teachers to tick by hand
- name
- allergies / special needs: `RecReg.MedicalDescription`, preceded by a white-on-black marker: **A** (has allergy text), **C** (`People.CustodyIssue`), **T** (`People.OkTransport`). No marker if none apply.
- parents, each in their own table row so long names or locations can't misalign parents with their locations (the child's other cells span those rows) (the living Primary Adults in the child's family; deceased people are excluded)
- each parent's location during the involvement's next meeting to end (so a meeting underway right now still counts): a meeting where they've been marked present, else an expected-attendance commitment (`Attend.Commitment` 1 or 2) to an overlapping meeting, else an involvement they belong to with an overlapping meeting, else blank. Volunteer Scheduler involvements (registration type 22) count only if the parent is actually scheduled for that meeting
- a blank notes column

**Leaders & Volunteers** (member types whose attendance type is Leader (10) or Volunteer (20)) appear at the bottom as a names-only table, one person per row, each with a checkbox.

## Setup

1. Create Special Content items: the Python script `ChildrenRoster` (`ChildrenRoster.py`) and two SQL scripts named exactly `ChildrenRoster` and `ChildrenRosterParents`.
2. Use it from an Involvement's Blue Toolbar. Only people in the current selection are shown.

## Notes

- A parent's location is the involvement name cut off at the first ':', followed by the meeting's own location in parentheses when it has one, e.g. `Worship (Sanctuary)`. If the meeting has no location text, one confirmed (approved) room reservation's name is used instead.
- Meetings with no end time (`Meetings.MeetingEnd` is nullable) are treated as zero minutes long. Meetings that merely touch (one ends as the next begins) don't count as overlapping; canceled meetings are ignored.
- Inactive member type Id 230 is excluded from the parent-location fallback.

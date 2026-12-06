-- Children Roster: the living primary adult(s) of one child, and where each is during the involvement's next meeting.
-- Variables declared (and escaped) by ChildrenRoster.py before this SQL runs:
--   @FamilyId int            = FamilyId of the child
--   @OrgId int               = OrganizationId of the roster involvement (excluded from the fallback lookup)
--   @MeetingStart datetime   = next meeting start; NULL if there is no upcoming meeting (locations then come back NULL)
--   @MeetingEnd datetime     = next meeting end; equal to the start when the meeting has no end time
--
-- Location, in order of preference:
--   1. a meeting overlapping the window where the parent has been marked present (Attend.AttendanceFlag = 1)
--   2. an expected-attendance commitment (Attend.Commitment 1 or 2, as in Calendar.py) to a meeting that overlaps the window
--   3. an involvement the parent belongs to that has a meeting overlapping the window
--   4. blank
-- In 2 and 3, Volunteer Scheduler involvements (RegistrationTypeId 22) only count when the parent is actually scheduled
-- for that meeting (an active TimeSlotMeetingVolunteers row); being enrolled or holding a stray commitment is not enough.
-- The location text is the involvement name cut off at the first ':' (if any), followed by the meeting's own
-- Location, if it has one, in parentheses. When the meeting has no location text, the name of one confirmed (approved)
-- room reservation for the meeting is used instead (alphabetically first, so the choice is stable).
-- Meetings with no MeetingEnd are treated as zero-length. Back-to-back meetings do not count as overlapping.
SELECT p.PeopleId,
       ISNULL(NULLIF(p.NickName, ''), p.FirstName) AS FirstName,
       p.LastName,
       COALESCE(
           (SELECT TOP 1 RTRIM(LEFT(o.OrganizationName, CHARINDEX(':', o.OrganizationName + ':') - 1))
                         + ISNULL(' (' + COALESCE(NULLIF(LTRIM(RTRIM(m.Location)), ''),
                                                  (SELECT TOP 1 rb.Name
                                                   FROM Reservations rv
                                                       JOIN Reservable rb ON rb.ReservableId = rv.ReservableId
                                                   WHERE rv.MeetingId = m.MeetingId
                                                     AND rv.ApprovalStatus = 1 -- approved / confirmed
                                                     AND rb.IsDeleted = 0
                                                   ORDER BY rb.Name)) + ')', '')
            FROM Attend a
                JOIN Meetings m ON m.MeetingId = a.MeetingId
                JOIN Organizations o ON o.OrganizationId = m.OrganizationId
            WHERE a.PeopleId = p.PeopleId
              AND a.AttendanceFlag = 1
              AND m.Canceled = 0
              AND ((m.MeetingDate < @MeetingEnd AND COALESCE(m.MeetingEnd, m.MeetingDate) > @MeetingStart) OR m.MeetingDate = @MeetingStart)
            ORDER BY m.MeetingDate),
           (SELECT TOP 1 RTRIM(LEFT(o.OrganizationName, CHARINDEX(':', o.OrganizationName + ':') - 1))
                         + ISNULL(' (' + COALESCE(NULLIF(LTRIM(RTRIM(m.Location)), ''),
                                                  (SELECT TOP 1 rb.Name
                                                   FROM Reservations rv
                                                       JOIN Reservable rb ON rb.ReservableId = rv.ReservableId
                                                   WHERE rv.MeetingId = m.MeetingId
                                                     AND rv.ApprovalStatus = 1 -- approved / confirmed
                                                     AND rb.IsDeleted = 0
                                                   ORDER BY rb.Name)) + ')', '')
            FROM Attend a
                JOIN Meetings m ON m.MeetingId = a.MeetingId
                JOIN Organizations o ON o.OrganizationId = m.OrganizationId
            WHERE a.PeopleId = p.PeopleId
              AND a.Commitment IN (1, 2)
              AND m.Canceled = 0
              AND ((m.MeetingDate < @MeetingEnd AND COALESCE(m.MeetingEnd, m.MeetingDate) > @MeetingStart) OR m.MeetingDate = @MeetingStart)
              AND (ISNULL(o.RegistrationTypeId, 0) <> 22
                   OR EXISTS (SELECT 1
                              FROM TimeSlotMeetingVolunteers tsmv
                                  JOIN TimeSlotMeetings tsm ON tsm.TimeSlotMeetingId = tsmv.TimeSlotMeetingId
                              WHERE tsm.MeetingId = m.MeetingId AND tsmv.PeopleId = p.PeopleId AND tsmv.IsActive = 1))
            ORDER BY m.MeetingDate),
           (SELECT TOP 1 RTRIM(LEFT(o.OrganizationName, CHARINDEX(':', o.OrganizationName + ':') - 1))
                         + ISNULL(' (' + COALESCE(NULLIF(LTRIM(RTRIM(m.Location)), ''),
                                                  (SELECT TOP 1 rb.Name
                                                   FROM Reservations rv
                                                       JOIN Reservable rb ON rb.ReservableId = rv.ReservableId
                                                   WHERE rv.MeetingId = m.MeetingId
                                                     AND rv.ApprovalStatus = 1 -- approved / confirmed
                                                     AND rb.IsDeleted = 0
                                                   ORDER BY rb.Name)) + ')', '')
            FROM OrganizationMembers om
                JOIN Organizations o ON o.OrganizationId = om.OrganizationId
                JOIN Meetings m ON m.OrganizationId = o.OrganizationId
            WHERE om.PeopleId = p.PeopleId
              AND om.OrganizationId <> @OrgId
              AND ISNULL(om.Pending, 0) = 0
              AND om.MemberTypeId <> 230 -- Inactive
              AND o.OrganizationStatusId = 30
              AND m.Canceled = 0
              AND ((m.MeetingDate < @MeetingEnd AND COALESCE(m.MeetingEnd, m.MeetingDate) > @MeetingStart) OR m.MeetingDate = @MeetingStart)
              AND (ISNULL(o.RegistrationTypeId, 0) <> 22
                   OR EXISTS (SELECT 1
                              FROM TimeSlotMeetingVolunteers tsmv
                                  JOIN TimeSlotMeetings tsm ON tsm.TimeSlotMeetingId = tsmv.TimeSlotMeetingId
                              WHERE tsm.MeetingId = m.MeetingId AND tsmv.PeopleId = p.PeopleId AND tsmv.IsActive = 1))
            ORDER BY m.MeetingDate)
       ) AS Location
FROM People p
WHERE p.FamilyId = @FamilyId
  AND p.PositionInFamilyId = 10 -- Primary Adult
  AND p.DeceasedDate IS NULL    -- living parents only
ORDER BY p.FirstName

-- Children Roster: everyone enrolled in the current involvement, with the data needed for the roster.
-- Variables declared (and escaped) by ChildrenRoster.py before this SQL runs:
--   @OrgId int = OrganizationId
-- Leader/volunteer vs. child is decided by the member type's attendance type (see ChildrenRoster.py).
SELECT p.PeopleId,
       p.FamilyId,
       ISNULL(NULLIF(p.NickName, ''), p.FirstName) AS FirstName,
       p.LastName,
       mt.AttendanceTypeId,
       rr.MedicalDescription,
       ISNULL(p.CustodyIssue, 0) AS CustodyIssue,
       ISNULL(p.OkTransport, 0) AS OkTransport
FROM OrganizationMembers om
    JOIN People p ON p.PeopleId = om.PeopleId
    JOIN lookup.MemberType mt ON mt.Id = om.MemberTypeId
    LEFT JOIN RecReg rr ON rr.PeopleId = p.PeopleId
WHERE om.OrganizationId = @OrgId
ORDER BY p.LastName, p.FirstName

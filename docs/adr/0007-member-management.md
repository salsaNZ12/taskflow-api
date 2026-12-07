# ADR-0007: Member management, password change and audit log access

- Status: accepted
- Date: 2026-12-07

## Context
Registration creates an organization with a single admin. Without more, member and viewer
accounts could only be created directly in the database, and the audit log could not be read.

## Decision
- **Admins create accounts** with `POST /members` (email, name, role, initial password) and
  manage them with `PATCH /members/{id}` (role, active flag). Listing is paginated and scoped to
  the admin's organization. Email-based invitations are deferred: they need an email service.
- **Users change their own password** with `POST /users/me/password` (needs the current
  password). All refresh tokens of that user are revoked, so every other session must log in
  again. This closes the gap of an admin knowing the initial password forever.
- **Deactivation** also revokes the user's refresh tokens; access tokens stop working at once
  because the user row is checked on every request (ADR-0005).
- **Admins cannot change their own role or status** (409). Combined with the fact that the
  acting admin stays an admin, an organization can never end up with no active admin.
- **Audit log** is readable with `GET /audit-logs` by admins only, scoped to their organization,
  newest first, with filters `entity_type`, `entity_id`, `actor_id` and cursor pagination.
  Events added: `member.create`, `member.update`, `user.password_change`.
- Emails stay globally unique (existing schema), so an email registered in another
  organization answers 409.

## Alternatives considered
- Invitation links by email: better UX and no admin-known password, needs email delivery,
  token storage and expiry. Planned as a later improvement.
- Allowing admins to demote themselves when another admin exists: more flexible, but needs a
  race-free "last admin" check; the simple rule is safer for now.

## Consequences
- The admin knows the initial password until the user changes it; the UI/docs should tell
  users to change it on first login.
- Audit entries are never deleted by the API; retention policy is a later concern.

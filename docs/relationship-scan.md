# CampusMind AI • Phase 13.6.3

This admin action compares announcements that you select together. It does not publish, remove or edit the announcements. Results use the existing AnnouncementRelationship table. No migration or retraining is needed.

## Install locally

With the virtual environment active, use the project directory that contains manage.py. Extract the archive there, keeping the folder structure. There are four new files and no replacement for admin.py. If a name is already in use, compare that file before merging.

1. Open `announcements/admin.py`. Add this import alongside your other imports.

   ```python
   from .relationship_scan import AnnouncementRelationshipAdmin, scan_selected
   ```

2. Inside `AnnouncementAdmin`, replace the current `actions` line. The first action is an existing method name and the second is an imported function.

   ```python
   actions = ["analyze_selected", scan_selected]
   ```

3. Replace the existing `admin.site.register(AnnouncementRelationship)` line at the bottom of the file with this single registration. Keep all other registrations.

   ```python
   admin.site.register(AnnouncementRelationship, AnnouncementRelationshipAdmin)
   ```

4. In PowerShell, run the system check and the tests, then start the normal local server.

   ```powershell
   python manage.py check
   python manage.py test announcements.test_relationship_scan --settings=config.relationship_test_settings
   python manage.py runserver
   ```

The test settings use a temporary SQLite database. The 10 tests replace embeddings with known vectors so the selection, matching rules, persistence and review permissions can be tested independently of model accuracy. Your normal server uses your existing database and embedding model. Keep the settings override on the test command only.

## First scan

Open http://127.0.0.1:8000/admin/ as the administrator. Under Announcements, select the checkboxes for IDs 1 through 5 after checking they are Pending Review. Choose **Check selected announcements for duplicates and contradictions** and press **Go**.

Five eligible notices give 10 unique pairs. The action skips Draft, Archived and non-editable notices. The scan can find zero flags. A zero count is plausible for the original synthetic notices. If your sample metadata has changed, the number of flagged pairs may also change.

Open **Announcement relationships** to inspect any saved pairs. Read the changes and both original notices before choosing Confirmed or Dismissed. An admin with change permission on the announcements and add and change permissions on relationships can run the scan. Manual creation of relationships is disabled in this admin.

## Interpreting a scan

- The batch filter uses normalized embeddings and the current similarity cutoff in `src/semantic_detector.py`. The existing contradiction detector makes the final decision for candidate pairs. Matching verified event IDs allow a comparison below the cutoff. Distinct verified IDs rule out a match.
- First and second are ordered by database ID to prevent a reverse duplicate. Publication dates determine which deadline is newer. Blank extracted values do not by themselves prove a change.
- The scan saves only findings that need review. Rerunning the scan updates pending findings, keeps past decisions and reports older pending flags that no longer match. Inspect these manually. A previously resolved pair is not automatically reopened if its content changes.
- The service works on the selected set. Include an older notice in your selection if you want a new notice checked against it. Start with small selections. For a large collection, the score matrix grows with the square of the number of selected notices.
- A warning that the selection changed means the notices were edited during analysis. Refresh the list and rescan. A failed scan rolls back the relationship writes and logs the error in the Django terminal.

## Remove the action

Restore the previous actions list and plain relationship registration, then remove the added import before removing the new Python files. Existing relationship rows remain in your database.

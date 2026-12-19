# CampusMind AI · Phase 13.6.4

## Install the admin action

Use your existing Phase 13.6.3 project. Stop the local server with Ctrl+C, then extract the ZIP into the folder containing manage.py. Merge the announcements and docs directories with the existing ones. The ZIP has no admin.py, settings, database files or migrations. You should see these new files.

- `announcements/publication.py`
- `announcements/templates/admin/announcements/publication_review.html`
- `announcements/test_publication.py`
- `docs/publication.md`

Make these three edits in `announcements/admin.py`.

1. Add one import with the current imports.

   ```python
   from .publication import PublicationAdmin
   ```

2. Replace the AnnouncementAdmin class declaration. Keep the existing decorator. Its first two lines should now read as follows.

   ```python
   @admin.register(Announcement)
   class AnnouncementAdmin(PublicationAdmin):
   ```

3. Replace the actions line inside the class.

   ```python
       actions = ["analyze_selected", scan_selected, "review_publication"]
   ```

Leave the rest of your code in place, including the existing save_model method calling super(), the scan import, and the separate AnnouncementRelationshipAdmin registration.

In the project root, with the virtual environment active, run these commands in order.

```powershell
python manage.py check
python manage.py test announcements.test_publication announcements.test_relationship_scan --settings=config.relationship_test_settings
python manage.py runserver
```

There are 14 publication tests and 10 existing relationship tests. The test-only settings from Phase 13.6.3 use an in-memory SQLite database. Only the test command uses this override. The normal server uses your configured local database. An isolated test exercises the real-origin path with disposable fixtures. Do not relabel synthetic examples to test publishing.

## Practice on records 33, 34 and 35

1. Sign in to http://127.0.0.1:8000/admin/ and open Announcements. Search for the TCS test notices. Select **only 35**. Choose **Review publication (one announcement)** and press **Go**.
2. The page should show **Publication blocked**, the synthetic origin warning, and links to 33–35 and 34–35 with minimum CGPA changing from 7.50 to 8.50. The action menu should not offer **Publish to students**. Use **Cancel and return to announcements** to leave all statuses unchanged.
3. To practice reviewing findings, open Announcement relationships. Inspect both announcements before changing a pair's Review status. You deliberately made 33 and 34 identical and gave 35 a different minimum CGPA for the same test event. If the original text matches those inputs, the duplicate and both contradictions are genuine test findings. Mark each of the three relationships **Confirmed** and save it. Use **Dismissed** for false positives only. No choice of CGPA is implied by confirming a conflict.
4. Optionally select all three notices again and run **Check selected announcements for duplicates and contradictions**. Expect **Prior decisions kept for 3 flagged pairs**. The three announcement statuses remain Pending Review unless you separately archive them.

Optional read-only SQL check in MySQL Workbench

```sql
SELECT id, status, data_origin, minimum_cgpa
FROM campusmind_db.announcements_announcement
WHERE id IN (33, 34, 35)
ORDER BY id;

SELECT first_announcement_id, second_announcement_id, relationship_type, review_status
FROM campusmind_db.announcements_announcementrelationship
WHERE first_announcement_id IN (33, 34, 35)
  AND second_announcement_id IN (33, 34, 35)
ORDER BY first_announcement_id, second_announcement_id;
```

## Publication rules in this version

The action is available to staff with change permission on announcements. The reviewer needs view or change permission on relationships. A superuser has both. No model changes are needed.

- Review one notice at a time. Opening the screen never publishes it. The reviewer must choose an action, tick the confirmation box and click Apply decision. A stale review cannot be applied if the notice or stored findings changed.
- Only real-origin notices in Pending Review with a title, description, source and manual category can be published. Check the actual source and verify the fields. A prediction alone is insufficient. Future publication dates and past application deadlines block publication. A blank publication date is filled with the local date when first published. An existing date is preserved.
- Run the relationship scan with the relevant peer notices selected before reviewing. This version reads stored flags and has no record of whether every possible pair was scanned. A pending flag blocks publication. A confirmed issue blocks the pair until the superseded notice is archived. A dismissed flag does not block it. For a genuine conflict, establish the correct version from the source before choosing which notice to archive.
- Published and archived notices are read-only in the ordinary edit form. Choose Unpublish and return to review before correcting a published notice. Restore as draft returns an archived notice to the draft stage. Synthetic origin is read-only for saved synthetic records.
- Status changes from this screen are recorded in Django Admin history. Publishing sets the existing status field, which can make a record available to services that read published notices. No student-facing pages or notifications are added here. Unpublishing does not recall information already seen.
- The checks apply to this Django Admin workflow. Direct scripts, SQL and any future API that changes status need equivalent validation. This page does not verify document permissions, source authenticity, or the accuracy of the classifier.

To uninstall the action, reverse the three admin.py edits before removing the four new files. Existing data and statuses remain unchanged.

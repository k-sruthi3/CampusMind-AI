# CampusMind AI · Phase 13.6.5

## Set up the student board

Keep your Phase 13.6.4 code and data. This package adds read-only Django views, templates, styles, a dashboard template tag and 16 tests. It requires neither a new dependency nor a migration.

1. Stop the development server using Ctrl+C. Extract the ZIP into the project folder next to manage.py. Merge the announcements and docs folders. Check that `announcements/student_board.py` is directly inside your existing announcements folder. If you already have a templatetags package, keep your current __init__.py.
2. Open `config/urls.py`. Make sure the import from django.urls includes both include and path. Add this one line inside urlpatterns, above the accounts include. Keep your admin and accounts routes.

   ```python
   path("announcements/", include("announcements.student_urls")),
   ```

   For example, a project with the two original routes will look like this.

   ```python
   from django.contrib import admin
   from django.urls import include, path

   urlpatterns = [
       path("admin/", admin.site.urls),
       path("announcements/", include("announcements.student_urls")),
       path("", include("accounts.urls")),
   ]
   ```

3. Open `templates/accounts/dashboard.html`. Paste both lines inside your main content block, after the profile section and its closing endif, immediately before the matching endblock. Keep the rest of the template. If it extends a base, leave the extends tag at the very top.

   ```django
   {% load campusmind_board %}
   {% campusmind_board %}
   ```

4. In a PowerShell window with your existing virtual environment active, run the checks in the project root.

   ```powershell
   python manage.py check
   python manage.py test announcements.test_student_board --settings=config.relationship_test_settings
   python manage.py runserver
   ```

The test command uses the temporary SQLite settings installed in Phase 13.6.3. The normal server uses your configured MySQL database. The new tests use temporary fixture data only. To check all three phases, use the following command in a separate terminal with the virtual environment active.

```powershell
python manage.py test announcements.test_student_board announcements.test_publication announcements.test_relationship_scan --settings=config.relationship_test_settings
```

Expected result with the previously supplied test modules installed: 40 tests (16 board, 14 publication, 10 scan).

## Test with your existing data

- Sign in as your local administrator and visit http://127.0.0.1:8000/announcements/preview/ while DEBUG is True. The amber staff preview banner should appear. With your last reported data, the count should be 35, including draft 34. The preview reads only synthetic notices in Draft or Pending Review. It never updates a record.
- Search for `TCS Software Developer Recruitment Test`. The three test records should appear. Open 35 and check the minimum CGPA of 8.50. Use Back to announcements, then check 33 and 34 for 7.50. The back link preserves the current filters and page.
- Click Internship while that search is active. No matches should appear. Clear filters, then try the Placement category, deadlines and another page. On phones use the Category dropdown and press Search to apply.
- Use a private browser window with an ordinary student account. The dashboard at http://127.0.0.1:8000/ links to the board at http://127.0.0.1:8000/announcements/. With only synthetic data you should see “No published announcements yet”. Directly opening /announcements/35/ or /announcements/preview/ as that student should return 404. Draft, archived, synthetic, unknown-origin and future-dated notices are excluded from student results, category counts, the dashboard and details.
- If an actual verified notice becomes available later, use the admin publication workflow. A real, published record with a publication date of today or earlier appears in the student feed. Do not change the origin or status of test notices for the student feed.

## How it works

The application assumes your existing accounts:dashboard, accounts:profile, accounts:logout and login routes, the Announcement fields from Phase 13.6.4, and standard Django app template and static-file discovery. It uses your configured local date. Published notices are campus-wide to signed-in users. No college or department access rules are inferred from the profile.

- The dashboard template tag shows up to three recent eligible notices. The list shows six per page.
- A search checks each word across title, description, company, role, location, source and category. It is a database keyword search. The ML models are not loaded by these views.
- Category totals change with the current words and deadline window. They are counted before applying the selected category, so you can compare other categories.
- Today or later includes today. Next 7 days covers today through six days from today. Past deadlines remain visible with a label. Missing deadlines are not treated as open applications.
- Preview is limited to active staff with view or change permission on announcements and DEBUG enabled. It has separate URLs and does not switch on through search parameters. Both live and preview details use their respective list visibility rules. Leave DEBUG disabled on public deployments.
- Only the first three dashboard links and widget styling are added to the existing dashboard. The board itself has its own navigation and CSS under announcements/static/announcements/board. No CDN or extra JS is needed.
- No changes are made to recommendations, RAG, documents or admin. The screen does not enforce per-student eligibility. Students can review visible criteria in the detail view.

## Troubleshooting

If the template tag is unknown, verify that announcements/templatetags/campusmind_board.py and its __init__.py are present. Restart the development server. If the board link does not resolve, verify the include statement is inside urlpatterns and that the path prefix occurs only once. If the preview gives 404, confirm you are using the development administrator account with permission to view notices. The signed-in student account is deliberately blocked. Avoid turning on DEBUG on a public site.

To uninstall, first remove the dashboard template entries and URL include, then remove only the files introduced by this package. The existing database is unchanged.

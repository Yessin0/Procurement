from django.contrib.auth.models import Group, User
from django.test import TestCase


class DataPageTests(TestCase):
    def test_only_administrators_see_the_page_and_its_menu_entry(self):
        admin = User.objects.create_superuser("root", password="x")
        analyst = User.objects.create_user("alice", password="x")
        analyst.groups.add(Group.objects.get_or_create(name="analyst")[0])

        self.client.force_login(admin)
        page = self.client.get("/data/")
        self.assertContains(page, 'id="upload-form"')
        self.assertContains(page, 'href="/data/"')

        self.client.force_login(analyst)
        self.assertEqual(self.client.get("/data/").status_code, 403)
        self.assertNotContains(self.client.get("/"), 'href="/data/"')

    def test_login_is_required(self):
        self.assertEqual(self.client.get("/data/").status_code, 302)
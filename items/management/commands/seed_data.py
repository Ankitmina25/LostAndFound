from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group
from django.utils import timezone
from datetime import timedelta
from items.models import (
    ItemCategory, Location, Item, PrivateDetail,
    MatchSuggestion, Claim, VerificationChallenge, CustodyRecord
)
from items.matching import find_and_save_matches_for_item


class Command(BaseCommand):
    help = "Populate database with campus categories, locations, demo users and sample lost & found items."

    def handle(self, *args, **kwargs):
        self.stdout.write("Seeding sample data for Campus Lost & Found...")

        # 1. Create User Roles & Demo Accounts
        security_group, _ = Group.objects.get_or_create(name='Security')

        # Admin User
        admin_user, _ = User.objects.get_or_create(username='admin', defaults={'email': 'admin@campus.edu', 'is_staff': True, 'is_superuser': True})
        admin_user.set_password('admin123')
        admin_user.save()

        # Security Officer
        security_user, _ = User.objects.get_or_create(username='security_guard', defaults={'email': 'guard@campus.edu', 'is_staff': True})
        security_user.set_password('guard123')
        security_user.groups.add(security_group)
        security_user.save()

        # Student User
        student_user, _ = User.objects.get_or_create(username='rahul_sharma', defaults={'email': 'rahul@student.campus.edu'})
        student_user.set_password('student123')
        student_user.save()

        self.stdout.write("Created demo accounts: admin, security_guard, rahul_sharma")

        # 2. Categories
        categories_data = [
            ("Laptops & Electronics", "Laptops, chargers, tablets, calculators", 30),
            ("Smartphones & Wearables", "Mobile phones, smartwatches, fitness bands", 30),
            ("Wallets, Cards & Keys", "Wallets, campus identity cards, room keys", 45),
            ("Bags & Backpacks", "College bags, gym bags, laptop sleeves", 30),
            ("Eyewear & Accessories", "Spectacles, sunglasses, jewellery", 20),
            ("Notebooks & Textbooks", "Course notes, textbooks, lab manuals", 60),
        ]
        cat_map = {}
        for name, desc, ret in categories_data:
            cat, _ = ItemCategory.objects.get_or_create(name=name, defaults={'description': desc, 'retention_days': ret})
            cat_map[name] = cat

        # 3. Campus Locations
        locations_data = [
            ("Central Library 2nd Floor Reading Room", "Academic Block"),
            ("Computer Lab 3 (CSE Department)", "Academic Block"),
            ("Main Food Court & Cafeteria", "Student Centre"),
            ("Indoor Badminton Court", "Sports Complex"),
            ("Boys Hostel 2 Common Room", "Hostel Zone"),
            ("Girls Hostel 1 Reception", "Hostel Zone"),
            ("Campus ATM & Bank Kiosk", "Commercial Area"),
        ]
        loc_map = {}
        for name, zone in locations_data:
            loc, _ = Location.objects.get_or_create(name=name, defaults={'campus_zone': zone})
            loc_map[name] = loc

        # 4. Seed Found Item with PRIVATE IDENTIFYING DETAILS
        found_laptop, created = Item.objects.get_or_create(
            title="Dell Inspiron 15 Silver Laptop",
            item_type="FOUND",
            defaults={
                'category': cat_map["Laptops & Electronics"],
                'location': loc_map["Central Library 2nd Floor Reading Room"],
                'event_date': timezone.now().date() - timedelta(days=2),
                'description': "Silver Dell 15-inch laptop found left on Desk #14 in the library second floor.",
                'reporter_name': "Pooja Verma",
                'reporter_contact': "pooja.v@campus.edu",
                'status': 'REPORTED',
            }
        )
        if created:
            PrivateDetail.objects.create(
                item=found_laptop,
                secret_detail="Gryffindor lion sticker on bottom right; battery has a white scratch; desktop wallpaper is interstellar black hole",
                verification_question="What sticker is on the laptop lid/corner, and what is the lock screen/wallpaper?",
                expected_answer="Gryffindor sticker and Interstellar wallpaper"
            )
            CustodyRecord.objects.create(
                item=found_laptop,
                custody_location="Central Library Security Desk Lockbox",
                officer_name="Officer Singh",
                officer_user=security_user,
                action_note="Item logged in custody"
            )

        # 5. Seed Lost Item that should match the found laptop!
        lost_laptop, _ = Item.objects.get_or_create(
            title="Dell 15 Laptop (Silver)",
            item_type="LOST",
            defaults={
                'category': cat_map["Laptops & Electronics"],
                'location': loc_map["Central Library 2nd Floor Reading Room"],
                'event_date': timezone.now().date() - timedelta(days=2),
                'description': "Lost my silver Dell Inspiron 15 laptop in the library reading room during evening study.",
                'reporter_name': "Rahul Sharma",
                'reporter_contact': "rahul@student.campus.edu",
                'reporter_user': student_user,
                'status': 'REPORTED',
            }
        )

        # Run matching
        find_and_save_matches_for_item(lost_laptop)
        find_and_save_matches_for_item(found_laptop)

        # 6. Seed Found Item (Smartwatch)
        found_watch, created_w = Item.objects.get_or_create(
            title="Black Boat Smartwatch",
            item_type="FOUND",
            defaults={
                'category': cat_map["Smartphones & Wearables"],
                'location': loc_map["Indoor Badminton Court"],
                'event_date': timezone.now().date() - timedelta(days=1),
                'description': "Black smartwatch with rubber strap found near Badminton Court bench.",
                'reporter_name': "Aman Gupta",
                'reporter_contact': "aman@campus.edu",
                'status': 'REPORTED',
            }
        )
        if created_w:
            PrivateDetail.objects.create(
                item=found_watch,
                secret_detail="Custom silicone strap with red buckle; alarm set for 6:15 AM",
                verification_question="What color is the strap buckle and what alarm is set on the watch?",
                expected_answer="Red buckle and 6:15 AM alarm"
            )

        # 7. Seed an Aged Unclaimed Item for Disposal Queue demonstration
        aged_bag, _ = Item.objects.get_or_create(
            title="Old Blue Wildcraft Backpack",
            item_type="FOUND",
            defaults={
                'category': cat_map["Bags & Backpacks"],
                'location': loc_map["Main Food Court & Cafeteria"],
                'event_date': timezone.now().date() - timedelta(days=45),  # 45 days old (> 30 days retention)
                'description': "Blue bag with umbrella and water bottle. Left in cafeteria.",
                'reporter_name': "Cafeteria Staff",
                'reporter_contact': "canteen@campus.edu",
                'status': 'REPORTED',
            }
        )

        self.stdout.write(self.style.SUCCESS("Successfully seeded all data!"))

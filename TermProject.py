"""
TermProject.py - Barbershop Manager

A command-line application that helps a barbershop manage its services,
price list, clients and appointments.

Features
- Show the service menu and price list
- Add services and update prices
- Register clients and keep each client's visit history
- Book, cancel and complete appointments (no double-booking a barber)
- Calculate the total with sales tax and tip
- Save and load all data with a JSON file
- Export a CSV sales report
- Display data in neat tables using the third-party "tabulate" library

Run it with:  python TermProject.py
"""

import csv
import json
import os
from datetime import date, datetime, timedelta

from tabulate import tabulate

DATA_FILE = "barbershop_data.json"
REPORT_FILE = "sales_report.csv"
SALES_TAX_RATE = 0.0825
OPEN_TIME = "09:00"
CLOSE_TIME = "19:00"
DATE_FORMAT = "%Y-%m-%d"
TIME_FORMAT = "%H:%M"


# ---------------------------------------------------------------------------
# Custom exceptions (error handling)
# ---------------------------------------------------------------------------
class ShopError(Exception):
    """Base class for all barbershop errors."""


class NotFoundError(ShopError):
    """Raised when a service, client or appointment ID does not exist."""


class BookingError(ShopError):
    """Raised when an appointment cannot be booked or changed."""


# ---------------------------------------------------------------------------
# Classes (object-oriented programming)
# ---------------------------------------------------------------------------
class Service:
    """One service on the price list, such as a haircut or beard trim."""

    def __init__(self, service_id, name, price, minutes):
        self.service_id = service_id
        self.name = name
        self.price = price
        self.minutes = minutes

    def to_dict(self):
        return {"service_id": self.service_id, "name": self.name,
                "price": self.price, "minutes": self.minutes}

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


class Client:
    """A customer with contact details and a visit history."""

    def __init__(self, client_id, name, phone, visits=None):
        self.client_id = client_id
        self.name = name
        self.phone = phone
        self.visits = visits if visits is not None else []

    def to_dict(self):
        return {"client_id": self.client_id, "name": self.name,
                "phone": self.phone, "visits": self.visits}

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


class Appointment:
    """A booked time slot for one client, one service and one barber."""

    def __init__(self, appt_id, client_id, service_id, barber, day, time,
                 status="booked", total=0.0):
        self.appt_id = appt_id
        self.client_id = client_id
        self.service_id = service_id
        self.barber = barber
        self.day = day
        self.time = time
        self.status = status
        self.total = total

    def to_dict(self):
        return {"appt_id": self.appt_id, "client_id": self.client_id,
                "service_id": self.service_id, "barber": self.barber,
                "day": self.day, "time": self.time,
                "status": self.status, "total": self.total}

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


class Barbershop:
    """Holds every service, client and appointment and enforces the shop rules."""

    def __init__(self, name="House of Fades", barbers=None):
        self.name = name
        self.barbers = barbers if barbers is not None else ["Kev", "Kwame"]
        self.services = {}
        self.clients = {}
        self.appointments = {}

    # ----- lookups -----
    def get_service(self, service_id):
        if service_id not in self.services:
            raise NotFoundError(f"No service with ID '{service_id}'.")
        return self.services[service_id]

    def get_client(self, client_id):
        if client_id not in self.clients:
            raise NotFoundError(f"No client with ID '{client_id}'.")
        return self.clients[client_id]

    def get_appointment(self, appt_id):
        if appt_id not in self.appointments:
            raise NotFoundError(f"No appointment with ID '{appt_id}'.")
        return self.appointments[appt_id]

    # ----- services and prices -----
    def add_service(self, name, price, minutes):
        if not name.strip():
            raise ValueError("Service name cannot be blank.")
        price = parse_price(price)
        minutes = int(minutes)
        if minutes <= 0 or minutes % 15 != 0:
            raise ValueError("Length must be a positive multiple of 15 minutes.")
        service_id = next_id("S", self.services)
        self.services[service_id] = Service(service_id, name.strip(), price, minutes)
        return self.services[service_id]

    def update_price(self, service_id, new_price):
        service = self.get_service(service_id)
        old_price = service.price
        service.price = parse_price(new_price)
        return old_price, service.price

    # ----- clients -----
    def add_client(self, name, phone):
        if not name.strip():
            raise ValueError("Name cannot be blank.")
        if not is_valid_phone(phone):
            raise ValueError(f"'{phone}' is not a valid 10-digit phone number.")
        client_id = next_id("C", self.clients)
        self.clients[client_id] = Client(client_id, name.strip(), format_phone(phone))
        return self.clients[client_id]

    # ----- appointments -----
    def book(self, client_id, service_id, barber, day, time):
        self.get_client(client_id)
        service = self.get_service(service_id)
        barber = barber.strip().title()
        if barber not in self.barbers:
            raise BookingError(f"'{barber}' does not work here. "
                               f"Barbers: {', '.join(self.barbers)}.")

        start = parse_slot(day, time)
        if start.date() < date.today():
            raise BookingError("Appointments cannot be booked in the past.")
        end = start + timedelta(minutes=service.minutes)
        if not fits_shop_hours(start, end):
            raise BookingError(f"The shop is open {OPEN_TIME} to {CLOSE_TIME}, "
                               f"and a {service.name} takes {service.minutes} minutes.")

        for appt in self.appointments.values():
            if appt.barber != barber or appt.status != "booked":
                continue
            other_start = parse_slot(appt.day, appt.time)
            other_end = other_start + timedelta(
                minutes=self.get_service(appt.service_id).minutes)
            if start < other_end and other_start < end:
                raise BookingError(f"{barber} is already booked at {appt.time} on {appt.day}.")

        appt_id = next_id("A", self.appointments)
        self.appointments[appt_id] = Appointment(
            appt_id, client_id, service_id, barber,
            start.strftime(DATE_FORMAT), start.strftime(TIME_FORMAT))
        return self.appointments[appt_id]

    def cancel(self, appt_id):
        appt = self.get_appointment(appt_id)
        if appt.status != "booked":
            raise BookingError(f"Appointment {appt_id} is already {appt.status}.")
        appt.status = "cancelled"
        return appt

    def complete(self, appt_id, tip_percent=0):
        appt = self.get_appointment(appt_id)
        if appt.status != "booked":
            raise BookingError(f"Appointment {appt_id} is already {appt.status}.")
        service = self.get_service(appt.service_id)
        receipt = calculate_total(service.price, tip_percent)
        appt.status = "completed"
        appt.total = receipt["total"]
        self.get_client(appt.client_id).visits.append({
            "day": appt.day, "service": service.name,
            "barber": appt.barber, "total": receipt["total"]})
        return receipt

    def schedule_for(self, day):
        booked = [a for a in self.appointments.values()
                  if a.day == day and a.status == "booked"]
        return sorted(booked, key=lambda a: (a.time, a.barber))


# ---------------------------------------------------------------------------
# Top-level functions
# ---------------------------------------------------------------------------
def next_id(prefix, records):
    """Return the next free ID, such as S001, C002 or A003."""
    number = len(records) + 1
    while f"{prefix}{number:03d}" in records:
        number += 1
    return f"{prefix}{number:03d}"


def parse_price(value):
    """Turn text like '$25' or '25.00' into a positive float."""
    try:
        price = round(float(str(value).replace("$", "").strip()), 2)
    except ValueError:
        raise ValueError(f"'{value}' is not a valid price.") from None
    if price <= 0:
        raise ValueError("Price must be more than $0.")
    return price


def calculate_total(price, tip_percent=0, tax_rate=SALES_TAX_RATE):
    """Return a receipt with the subtotal, tax, tip and total."""
    if tip_percent < 0:
        raise ValueError("Tip cannot be negative.")
    tax = round(price * tax_rate, 2)
    tip = round(price * tip_percent / 100, 2)
    return {"subtotal": price, "tax": tax, "tip": tip,
            "total": round(price + tax + tip, 2)}


def is_valid_phone(phone):
    """Check for a 10-digit US phone number. Spaces, dashes and () are ignored."""
    digits = "".join(ch for ch in phone if ch.isdigit())
    return len(digits) == 10


def format_phone(phone):
    """Format a phone number as (555) 123-4567."""
    digits = "".join(ch for ch in phone if ch.isdigit())
    return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"


def parse_slot(day, time):
    """Turn a date (YYYY-MM-DD) and time (HH:MM) into a datetime."""
    try:
        return datetime.strptime(f"{day} {time}", f"{DATE_FORMAT} {TIME_FORMAT}")
    except ValueError:
        raise ValueError("Use the date format YYYY-MM-DD and the time format HH:MM, "
                         "such as 2026-12-05 and 14:30.") from None


def fits_shop_hours(start, end):
    """Return True if the appointment starts and ends within opening hours."""
    opening = datetime.combine(start.date(), datetime.strptime(OPEN_TIME, TIME_FORMAT).time())
    closing = datetime.combine(start.date(), datetime.strptime(CLOSE_TIME, TIME_FORMAT).time())
    return opening <= start and end <= closing


def save_shop(shop, path=DATA_FILE):
    """Write the whole shop to a JSON file."""
    data = {
        "name": shop.name,
        "barbers": shop.barbers,
        "services": [s.to_dict() for s in shop.services.values()],
        "clients": [c.to_dict() for c in shop.clients.values()],
        "appointments": [a.to_dict() for a in shop.appointments.values()],
    }
    try:
        with open(path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2)
    except OSError as error:
        print(f"Could not save data: {error}")
        return False
    return True


def load_shop(path=DATA_FILE):
    """Read the JSON file. Start with sample data if it is missing or damaged."""
    if not os.path.exists(path):
        return create_sample_shop()
    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
        shop = Barbershop(data["name"], data["barbers"])
        for item in data["services"]:
            shop.services[item["service_id"]] = Service.from_dict(item)
        for item in data["clients"]:
            shop.clients[item["client_id"]] = Client.from_dict(item)
        for item in data["appointments"]:
            shop.appointments[item["appt_id"]] = Appointment.from_dict(item)
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        print(f"Data file is damaged ({error}). Starting with sample data.")
        return create_sample_shop()
    return shop


def create_sample_shop():
    """Build a starter price list and clients for the first run."""
    shop = Barbershop()
    shop.add_service("Classic Haircut", 40, 30)
    shop.add_service("Skin Fade", 45, 45)
    shop.add_service("Beard Trim & Line-Up", 40, 30)
    shop.add_service("Haircut & Beard Combo", 55, 60)
    shop.add_service("Hot Towel Shave", 40, 30)
    shop.add_service("Kids Cut (12 & under)", 30, 30)
    shop.add_client("Jordan Miles", "312-555-0142")
    shop.add_client("Chris Daniels", "312-555-0178")
    return shop


def export_sales_report(shop, path=REPORT_FILE):
    """Write every completed appointment to a CSV file and return the total sales."""
    total_sales = 0.0
    try:
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["Appointment", "Date", "Time", "Client",
                             "Service", "Barber", "Total"])
            for a in shop.appointments.values():
                if a.status == "completed":
                    writer.writerow([a.appt_id, a.day, a.time,
                                     shop.get_client(a.client_id).name,
                                     shop.get_service(a.service_id).name,
                                     a.barber, f"{a.total:.2f}"])
                    total_sales += a.total
            writer.writerow([])
            writer.writerow(["", "", "", "", "", "Total sales", f"{total_sales:.2f}"])
    except OSError as error:
        print(f"Could not write report: {error}")
        return None
    return round(total_sales, 2)


def format_price_list(shop):
    """Return the service menu as a printable table."""
    if not shop.services:
        return "No services yet."
    rows = [[s.service_id, s.name, f"${s.price:.2f}", f"{s.minutes} min"]
            for s in shop.services.values()]
    return tabulate(rows, headers=["ID", "Service", "Price", "Time"],
                    tablefmt="grid", disable_numparse=True)


def format_schedule(shop, appointments):
    """Return a list of appointments as a printable table."""
    if not appointments:
        return "No appointments booked."
    rows = [[a.appt_id, a.time, a.barber, shop.get_client(a.client_id).name,
             shop.get_service(a.service_id).name] for a in appointments]
    return tabulate(rows, headers=["ID", "Time", "Barber", "Client", "Service"],
                    tablefmt="grid", disable_numparse=True)


def format_visits(client):
    """Return one client's visit history as a printable table."""
    if not client.visits:
        return f"{client.name} has no completed visits yet."
    rows = [[v["day"], v["service"], v["barber"], f"${v['total']:.2f}"]
            for v in client.visits]
    return tabulate(rows, headers=["Date", "Service", "Barber", "Total"],
                    tablefmt="grid", disable_numparse=True)


def format_receipt(receipt):
    """Return a receipt as a printable table."""
    rows = [["Subtotal", f"${receipt['subtotal']:.2f}"],
            [f"Sales tax ({SALES_TAX_RATE:.2%})", f"${receipt['tax']:.2f}"],
            ["Tip", f"${receipt['tip']:.2f}"],
            ["TOTAL", f"${receipt['total']:.2f}"]]
    return tabulate(rows, tablefmt="grid", disable_numparse=True)


def ask(prompt):
    """Ask for text input and strip extra spaces."""
    return input(prompt).strip()


def show_menu(shop):
    print(f"""
========== {shop.name.upper()} ==========
 1. View services & prices   6. Complete appointment
 2. Add a service            7. Register a client
 3. Update a price           8. View client visits
 4. Book an appointment      9. Export sales report
 5. View day's schedule     10. Cancel appointment
 0. Save and exit
==================================================""")


def main():
    shop = load_shop()
    print(f"Welcome to {shop.name}! Data loaded.")

    while True:
        show_menu(shop)
        choice = ask("Choose an option: ")
        try:
            if choice == "1":
                print(format_price_list(shop))

            elif choice == "2":
                service = shop.add_service(ask("Service name: "), ask("Price: $"),
                                           ask("Length in minutes (15, 30, 45...): "))
                print(f"Added {service.name} for ${service.price:.2f} (ID {service.service_id}).")

            elif choice == "3":
                old, new = shop.update_price(ask("Service ID: ").upper(), ask("New price: $"))
                print(f"Price changed from ${old:.2f} to ${new:.2f}.")

            elif choice == "4":
                print(format_price_list(shop))
                appt = shop.book(ask("Client ID: ").upper(), ask("Service ID: ").upper(),
                                 ask(f"Barber ({', '.join(shop.barbers)}): "),
                                 ask("Date (YYYY-MM-DD): "), ask("Time (HH:MM, 24-hour): "))
                print(f"Booked! Appointment {appt.appt_id} with {appt.barber} "
                      f"on {appt.day} at {appt.time}.")

            elif choice == "5":
                day = ask("Date (YYYY-MM-DD, or press Enter for today): ")
                day = day or date.today().strftime(DATE_FORMAT)
                print(format_schedule(shop, shop.schedule_for(day)))

            elif choice == "6":
                appt_id = ask("Appointment ID: ").upper()
                tip = ask("Tip percent (0, 15, 20...): ") or "0"
                receipt = shop.complete(appt_id, float(tip))
                print(format_receipt(receipt))

            elif choice == "7":
                client = shop.add_client(ask("Name: "), ask("Phone: "))
                print(f"Registered {client.name}. Client ID: {client.client_id}")

            elif choice == "8":
                print(format_visits(shop.get_client(ask("Client ID: ").upper())))

            elif choice == "9":
                total = export_sales_report(shop)
                if total is not None:
                    print(f"Report saved to {REPORT_FILE}. Total sales: ${total:.2f}")

            elif choice == "10":
                appt = shop.cancel(ask("Appointment ID: ").upper())
                print(f"Appointment {appt.appt_id} cancelled.")

            elif choice == "0":
                if save_shop(shop):
                    print("Data saved. Goodbye!")
                break

            else:
                print("Please choose a number from the menu.")

        except (ShopError, ValueError) as error:
            print(f"Error: {error}")
        else:
            if choice in {"2", "3", "4", "6", "7", "10"}:
                save_shop(shop)  # save after every change


if __name__ == "__main__":
    main()

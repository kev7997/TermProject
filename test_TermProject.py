"""Tests for TermProject.py. Run with:  pytest test_TermProject.py"""

from datetime import date, timedelta

import pytest

from TermProject import (BookingError, NotFoundError, Barbershop,
                         calculate_total, is_valid_phone, load_shop,
                         parse_price, save_shop)

TOMORROW = (date.today() + timedelta(days=1)).strftime("%Y-%m-%d")


def make_shop():
    shop = Barbershop("Test Shop", ["Kev", "Kwame"])
    shop.add_service("Classic Haircut", 25, 30)   # S001
    shop.add_service("Haircut & Beard", 40, 60)   # S002
    shop.add_client("Jordan Miles", "312-555-0142")  # C001
    shop.add_client("Chris Daniels", "312-555-0178")  # C002
    return shop


def test_calculate_total():
    receipt = calculate_total(25, 20, tax_rate=0.08)
    assert receipt == {"subtotal": 25, "tax": 2.0, "tip": 5.0, "total": 32.0}
    with pytest.raises(ValueError):
        calculate_total(25, -5)


def test_parse_price():
    assert parse_price("$25") == 25.0
    assert parse_price("19.999") == 20.0
    with pytest.raises(ValueError):
        parse_price("free")
    with pytest.raises(ValueError):
        parse_price("0")


def test_is_valid_phone():
    assert is_valid_phone("(312) 555-0142")
    assert not is_valid_phone("555-0142")


def test_update_price():
    shop = make_shop()
    assert shop.update_price("S001", "28") == (25, 28.0)


def test_no_double_booking():
    shop = make_shop()
    shop.book("C001", "S002", "Kev", TOMORROW, "10:00")  # 10:00-11:00
    with pytest.raises(BookingError):
        shop.book("C002", "S001", "Kev", TOMORROW, "10:30")  # overlaps
    shop.book("C002", "S001", "Kwame", TOMORROW, "10:30")      # other barber is fine
    shop.book("C002", "S001", "Kev", TOMORROW, "11:00")     # right after is fine


def test_outside_shop_hours():
    shop = make_shop()
    with pytest.raises(BookingError):
        shop.book("C001", "S002", "Kev", TOMORROW, "18:30")  # would end at 19:30


def test_complete_and_history():
    shop = make_shop()
    appt = shop.book("C001", "S001", "Kwame", TOMORROW, "12:00")
    receipt = shop.complete(appt.appt_id, tip_percent=20)
    assert receipt["tip"] == 5.0
    assert shop.clients["C001"].visits[0]["service"] == "Classic Haircut"
    with pytest.raises(BookingError):
        shop.cancel(appt.appt_id)  # already completed


def test_unknown_client():
    shop = make_shop()
    with pytest.raises(NotFoundError):
        shop.book("C999", "S001", "Kev", TOMORROW, "12:00")


def test_save_and_load(tmp_path):
    shop = make_shop()
    shop.book("C001", "S001", "Kev", TOMORROW, "09:00")
    path = tmp_path / "data.json"
    assert save_shop(shop, path)
    loaded = load_shop(path)
    assert loaded.services["S002"].price == 40
    assert loaded.appointments["A001"].barber == "Kev"

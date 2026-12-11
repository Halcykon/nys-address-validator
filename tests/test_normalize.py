from validator.normalize import from_parts, house_key, parse_full, street_key, zip_key
from validator.router import borough_for


def test_street_key_equivalents():
    assert street_key("West 42nd Street") == street_key("W 42 ST") == "W 42 ST"
    assert street_key("Saint Paul St.") == street_key("ST PAUL STREET")
    assert street_key("Avenue of the Americas") == "AVENUE OF THE AMERICAS"
    assert street_key("Main Street West") == "MAIN ST W"
    assert street_key("Fifth Avenue") == "5 AVE"


def test_house_and_zip():
    assert house_key("0012") == "12"
    assert house_key("37-15") == "37-15"
    assert zip_key("6390") == "06390"
    assert zip_key("12207-1234") == "12207"
    assert zip_key("122071234") == "12207"
    assert zip_key("12207.0") == "12207"
    assert zip_key("") == ""


def test_from_parts_moves_number_and_unit():
    a = from_parts(None, "123 Main St Apt 4B", None, "Albany", "12207")
    assert (a.house, a.unit) == ("123", "4B")
    assert a.street_key == "MAIN ST"


def test_parse_full():
    a = parse_full("268 West 42nd Street Apt 4B, New York NY 10036")
    assert a.house_key == "268"
    assert a.street_key == "W 42 ST"
    assert a.unit == "4B"
    assert a.zip_key == "10036"


def test_router():
    assert borough_for(from_parts("1", "x", city="Brooklyn")) == 3
    assert borough_for(from_parts("1", "x", zip="11101")) == 4
    assert borough_for(from_parts("1", "x", city="Astoria")) == 4
    assert borough_for(from_parts("1", "x", city="New York", zip="12207")) is None
    assert borough_for(from_parts("1", "x", city="Albany", zip="12207")) is None

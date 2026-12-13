import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dealfinder.units import unit_of, per_unit

def test_sizes():
    assert unit_of("OMO Pluss Color Vaskepulver 3,7kg") == (3.7, "kg")
    assert unit_of("Zalo Ultra Oppvaskmiddel 5000ml") == (5.0, "l")
    assert unit_of("Cola Zero 24 x 0,33 l") == (7.92, "l")
    assert unit_of("Miele UltraPhase Vaskemiddel 1.4L 6-pack") == (8.4, "l")
    assert unit_of("Finish Powerball Maskinoppvasktabletter 90st") == (90, "stk")
    assert unit_of("Miele Powerdisk Eco Patron 6 St") == (6, "stk")
    assert unit_of("Samsung T7 Bærbar SSD 2TB", "Harddisker og SSD") == (2.0, "tb")
    assert unit_of("SanDisk microSD 512GB", "Lagringsmedia") == (0.512, "tb")

def test_no_false_units():
    assert unit_of("Samsung Galaxy S26 5G 12GB RAM 256GB", "Mobiltelefoner") is None
    assert unit_of("Apple iPhone 17 256GB") is None
    assert unit_of("Nintendo Switch 2 + Mario Kart World") is None
    assert unit_of("Castrol Edge 5W-30 LL 4L") == (4.0, "l")
    assert per_unit(4990, 2.0, "tb") == (2495.0, "kr/TB")

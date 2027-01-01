/// An invented flat, in the format of SENSE's own floor plans. It is nobody's real home.
/// Kept in code so that it is part of the compiled server.
const demoPlanJson = r'''
{
  "_about": ["An invented flat for the online demo. It is not anyone's real home.", "Distances are in walking steps."],
  "walks": [
    ["gate", "up", 3, "hall_low"],
    ["hall_low", "up", 3, "hall_mid"],
    ["hall_mid", "up", 4, "hall_top"],
    ["hall_low", "left", 3, "hall_west"],
    ["hall_mid", "left", 4, "kitchen_door"],
    ["hall_mid", "right", 4, "guest_door"],
    ["hall_top", "up", 2, "myroom_door"],
    ["hall_low", "up-right", 2, "hall_sofa"],
    ["kitchen_door", "left", 1, "kitchen_1"],
    ["kitchen_1", "left", 4, "kitchen_5"],
    ["kitchen_5", "up", 2, "kitchen_7"],
    ["myroom_door", "up", 1, "myroom_1"],
    ["myroom_1", "up", 3, "myroom_4"],
    ["myroom_4", "left", 3, "myroom_west"],
    ["myroom_4", "right", 3, "myroom_east"],
    ["guest_door", "right", 1, "guest_1"],
    ["guest_1", "right", 4, "guest_5"],
    ["guest_5", "up", 2, "guest_7"]
  ],
  "rooms": {
    "hall": {"stand": "hall_mid", "door": null, "aliases": ["living room", "drawing room"]},
    "kitchen": {"stand": "kitchen_1", "door": "kitchen_door", "aliases": ["rasoi"]},
    "my room": {"stand": "myroom_1", "door": "myroom_door", "aliases": ["my bedroom"]},
    "guest room": {"stand": "guest_1", "door": "guest_door", "aliases": ["spare room"]}
  },
  "ambiguous": {"bed": ["my bed", "guest bed"], "bedroom": ["my room", "guest room"]},
  "places": {
    "main gate": {"stand": "gate", "side": "down", "back_to_it": true, "aliases": ["front door", "main door", "entrance"]},
    "shoe rack": {"stand": "gate", "side": "right", "aliases": []},
    "balcony door": {"stand": "hall_west", "side": "left", "aliases": ["balcony"]},
    "hall sofa": {"stand": "hall_sofa", "side": "right", "aliases": ["sofa"]},
    "dining table": {"stand": "hall_top", "side": "left", "aliases": []},
    "tv cabinet": {"stand": "hall_top", "side": "right", "aliases": ["television"]},
    "mandir": {"stand": "kitchen_door", "side": "up", "aliases": ["temple", "puja place"]},
    "fridge": {"stand": "kitchen_1", "side": "up", "aliases": []},
    "stove": {"stand": "kitchen_5", "side": "down", "aliases": ["gas", "gas stove"]},
    "kitchen sink": {"stand": "kitchen_5", "side": "left", "aliases": []},
    "kitchen cupboard": {"stand": "kitchen_7", "side": "up", "aliases": []},
    "my bed": {"stand": "myroom_4", "side": "up", "aliases": []},
    "my cupboard": {"stand": "myroom_west", "side": "left", "aliases": ["wardrobe"]},
    "my washroom": {"stand": "myroom_east", "side": "right", "aliases": ["washroom", "bathroom"]},
    "guest bed": {"stand": "guest_7", "side": "up", "aliases": []},
    "study table": {"stand": "guest_5", "side": "right", "aliases": ["desk"]}
  }
}
''';

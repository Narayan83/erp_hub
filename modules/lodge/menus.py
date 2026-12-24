MENUS: list[tuple[str, str, str | None, int]] = [
    ("front_desk", "Front Desk", None, 12),
    ("masters", "Masters", None, 20),
    ("billing", "Billing", None, 30),
    ("staff", "Staff", None, 30),
    ("reports", "Reports & Analytics", None, 50),

    # Front desk
    ("room_check_in", "Room Check-In", "front_desk", 1),
    ("room_booking", "Room Booking", "front_desk", 2),
    ("additional_advance", "Additional Advance", "front_desk", 3),
    ("room_change", "Room Change", "front_desk", 4),
    ("room_shift", "Room Shifting", "front_desk", 5),
    ("room_close", "Partial Room Check-Out", "front_desk", 6),
    ("extra_bed_entry", "Extra Bed Entry", "front_desk", 7),
    ("food_bill_entry", "Food Bill Entry", "front_desk", 8),
    ("party_hall_billing", "Party Hall Billing", "front_desk", 9),
    ("final_bill", "Final Bill / Check-Out", "front_desk", 10),
    ("open_stays", "Open Stays", "front_desk", 11),

    # Masters
    ("room_type_master", "Room Type Master", "masters", 2),
    ("room_master", "Room Master", "masters", 3),
    ("party_hall_master", "Party Hall Master", "masters", 4),
    ("product_master", "Product Master", "masters", 5),
    ("gst_slab_settings", "GST Slab Settings", "masters", 6),
    ("lodge_settings", "Lodge Settings", "masters", 7),
    ("staff_master", "Staff Master", "staff", 1),

    # Billing quick links
    ("guest_lookup", "Guest Lookup", "billing", 1),
    ("direct_final_bill", "Direct Final Bill", "billing", 2),
    ("final_bill_modify", "Final Bill Modification", "billing", 3),

    # Reports
    ("lodge_analytics", "Lodge Analytics", "reports", 1),
    ("daily_collection_report", "Daily Collection Report", "reports", 2),
    ("gst_details_report", "GST Details Report", "reports", 3),
    ("room_collection_report", "Room-wise Collection", "reports", 4),
    ("daywise_collection_report", "Day-wise Collection", "reports", 5),
]
LODGE_MENUS = MENUS

from datetime import date, datetime

from app.extract import extract_document, norm_label


TODAY = date(2026, 12, 7)


def _read(text, **kwargs):
    kwargs.setdefault("today", TODAY)
    return extract_document(text, **kwargs)


def _labeled(result, label, kind=None):
    wanted = norm_label(label)
    return [
        fact
        for fact in result.facts
        if norm_label(fact.label) == wanted and (kind is None or fact.kind == kind)
    ]


def test_receipt_fields_date_and_total():
    result = _read(
        """
        BLUE BOTTLE COFFEE
        12/07/2026 8:14 AM
        Latte 5.50
        Oat Milk 0.75
        Subtotal 6.25
        Tax 0.52
        Total $6.77
        VISA 4111
        """
    )
    assert result.kind == "receipt"
    assert result.title == "BLUE BOTTLE COFFEE"
    assert result.noted_on == "2026-12-07"
    assert result.noted_at == "08:14"
    assert _labeled(result, "Date", "date")[0].value_text == "2026-12-07"
    assert _labeled(result, "Time", "time")[0].value_text == "08:14"
    assert not _labeled(result, "BLUE")
    total = _labeled(result, "Total", "money")
    assert total[-1].value_number == 6.77
    assert total[-1].unit == "USD"
    assert _labeled(result, "Latte", "money")[0].value_number == 5.50
    assert _labeled(result, "Subtotal", "money")[0].value_number == 6.25
    visa = _labeled(result, "VISA")
    assert visa and visa[0].value_number is None


def test_invoice_keeps_the_number_out_of_the_sum_and_the_amount_due():
    result = _read("Northwind Supply\nInvoice: 10421\nAmount Due: $80.00\nDue Date: March 1, 2026")
    assert result.kind == "invoice"
    assert result.noted_on == "2026-03-01"
    invoice = _labeled(result, "Invoice")[0]
    assert invoice.value_text == "10421"
    assert invoice.value_number is None
    due = _labeled(result, "Amount Due", "money")[0]
    assert due.value_number == 80
    assert due.unit == "USD"


def test_thousands_euro_and_a_refund():
    result = _read("Total $1,234.56\nFee €12,50\nCredit ($4.00)")
    assert _labeled(result, "Total", "money")[0].value_number == 1234.56
    euro = [fact for fact in result.facts if fact.unit == "EUR"]
    assert euro and euro[0].value_number == 12.50
    credit = _labeled(result, "Credit", "money")[0]
    assert credit.value_number == -4


def test_a_phone_and_a_date_are_not_money():
    result = _read("Call +1 (555) 010-0191 on 12/07/2026 about the visit.")
    assert any(fact.kind == "phone" for fact in result.facts)
    assert any(fact.kind == "date" and fact.value_text == "2026-12-07" for fact in result.facts)
    assert not any(fact.kind == "money" for fact in result.facts)


def test_nutrition_label():
    result = _read(
        """
        Nutrition Facts
        Serving size 1 cup
        Calories 250
        Total Fat 8g
        Sodium 480mg
        Protein 12g
        """
    )
    assert result.kind == "label"
    assert result.title == "Nutrition Facts"
    assert _labeled(result, "Calories", "measure")[0].value_number == 250
    assert _labeled(result, "Calories", "measure")[0].unit == "cal"
    fat = _labeled(result, "Total Fat", "measure")[0]
    assert fat.value_number == 8
    assert fat.unit == "g"
    assert fat.kind == "measure"
    assert _labeled(result, "Sodium", "measure")[0].unit == "mg"
    assert _labeled(result, "Protein", "measure")[0].value_number == 12


def test_business_card():
    result = _read(
        """
        Ada Lovelace
        Analytical Engines
        ada@example.com
        +1 (555) 010-0191
        https://example.com
        """
    )
    assert result.kind == "card"
    assert result.title == "Ada Lovelace"
    assert any(fact.kind == "email" and fact.value_text == "ada@example.com" for fact in result.facts)
    assert any(fact.kind == "phone" for fact in result.facts)
    assert any(fact.kind == "url" and fact.value_text == "https://example.com" for fact in result.facts)


def test_table_becomes_numeric_columns():
    result = _read(
        """
        Month    Sales    Returns
        Jan      10       1
        Feb      12       0
        Mar      9        2
        """
    )
    assert result.kind == "table"
    sales = _labeled(result, "Sales")
    assert sorted(fact.value_number for fact in sales) == [9, 10, 12]


def test_grocery_list_is_a_form_and_keeps_the_note():
    result = _read("Milk: 2\nEggs: 12\nBread: 1\nRemember to call the shop before noon.")
    assert result.kind == "form"
    assert _labeled(result, "Milk")[0].value_number == 2
    assert any(fact.kind == "text" and "shop" in fact.value_text for fact in result.facts)


def test_blood_pressure_and_weight():
    result = _read("Name: Jane Doe\nBP: 118/76\nWeight: 162 lb")
    pressure = [fact for fact in result.facts if fact.kind == "ratio"][0]
    assert pressure.value_text == "118/76"
    assert pressure.value_number == 118
    weight = _labeled(result, "Weight", "measure")[0]
    assert weight.value_number == 162
    assert weight.unit == "lb"


def test_percent_miles_and_a_yearless_date():
    january = date(2027, 1, 3)
    result = _read("Tip 18%\nDistance 3.2 miles\nTue, Dec 1", today=january)
    assert _labeled(result, "Tip", "percent")[0].value_number == 18
    assert _labeled(result, "Distance", "measure")[0].unit == "mi"
    assert result.noted_on == "2026-12-01"


def test_uneven_gaps_still_use_the_header_and_every_row():
    result = _read("Month Sales  Returns\nJan  10  1\nFeb  12  0\nMar 9  2")
    assert result.kind == "table"
    assert not any(fact.kind == "date" for fact in result.facts)
    assert sorted(fact.value_number for fact in _labeled(result, "Sales")) == [9, 10, 12]
    assert sorted(fact.value_number for fact in _labeled(result, "Returns")) == [0, 1, 2]


def test_a_dated_sentence_keeps_the_year():
    result = _read("Meet March 3, 2026 at the office to review the notes.")
    assert any(fact.kind == "date" and fact.value_text == "2026-03-03" for fact in result.facts)


def test_prose_note_and_a_blank_picture():
    note = _read("The basement door sticks when it rains and the latch needs a new screw.")
    assert note.kind == "note"
    assert any(fact.kind == "text" for fact in note.facts)
    blank = _read("   ")
    assert blank.kind == "photo"
    assert blank.facts == []
    assert blank.summary == "No text found in this picture."


def test_duplicate_total_is_kept_once_and_exif_fills_a_missing_date():
    result = _read(
        "Cafe\nTotal $6.77\nTotal $6.77",
        exif_when=datetime(2026, 12, 2, 9, 5),
    )
    assert len(_labeled(result, "Total", "money")) == 1
    assert result.noted_on == "2026-12-02"
    assert result.noted_at == "09:05"


def test_statement_uses_the_new_balance_as_its_total():
    result = _read("Account Summary\nPrevious Balance 100.00\nPayment 40.00\nNew Balance 60.00")
    assert result.kind == "statement"
    assert _labeled(result, "New Balance", "money")[0].value_number == 60
    assert _labeled(result, "Previous Balance", "money")[0].value_number == 100

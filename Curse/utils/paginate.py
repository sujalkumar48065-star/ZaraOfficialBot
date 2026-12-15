from math import ceil
from typing import List

from pyrogram.types import InlineKeyboardButton

from Curse.utils.text_style import smallcaps


class EqInlineKeyboardButton(InlineKeyboardButton):
    def __eq__(self, other):
        return self.text == other.text

    def __lt__(self, other):
        return self.text < other.text

    def __gt__(self, other):
        return self.text > other.text


def _module_name(module_key):
    return module_key.split(".", 1)[1] if "." in module_key else module_key


def paginate_modules(
    page_n: int,
    module_dict: List[str],
    prefix: str,
    button_vertically: int = 4,
    button_horizontally: int = 3,
) -> List[List[EqInlineKeyboardButton]]:
    rows_of_modules = None
    total_modules = len(module_dict)
    max_num_pages = max(1, ceil(total_modules / (button_vertically * button_horizontally)))
    modulo_page = page_n % max_num_pages

    module_keys = sorted(module_dict)
    start_index = modulo_page * button_vertically * button_horizontally
    end_index = start_index + button_vertically * button_horizontally
    window = module_keys[start_index:end_index]

    modules = [
        EqInlineKeyboardButton(
            smallcaps(_module_name(x).replace("_", " ").title()),
            callback_data=f"{prefix}_module({modulo_page},{_module_name(x).lower()})",
        )
        for x in window
    ]
    # Calm, deliberate palette: modules are blue, paging is green and only
    # destructive navigation is red.
    for module in modules:
        module.style = "primary"

    rows_of_modules = [
        modules[i : i + button_horizontally]
        for i in range(0, len(modules), button_horizontally)
    ]

    prev_btn = EqInlineKeyboardButton(
        smallcaps("Prev"), callback_data=f"{prefix}_prev({modulo_page})"
    )
    prev_btn.style = "success"
    back_btn = EqInlineKeyboardButton(smallcaps("Back"), callback_data="start_back")
    back_btn.style = "danger"
    next_btn = EqInlineKeyboardButton(
        smallcaps("Next"), callback_data=f"{prefix}_next({modulo_page})"
    )
    next_btn.style = "success"
    nav_row = [prev_btn, back_btn, next_btn]

    if not rows_of_modules:
        back_only = EqInlineKeyboardButton(
            smallcaps("Back"), callback_data=f"{prefix}_back(0)"
        )
        back_only.style = "danger"
        return [[back_only]]

    return rows_of_modules + [nav_row]

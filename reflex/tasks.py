"""12 benchmark tasks. `ok` is a JS expression over the page; `expect` lists the only elements a click may land on."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Task:
    name: str
    page: str
    kind: str  # simple, correction, multi, drift
    ok: str
    expect: str


TASKS = [
    Task("submit", "form", "simple", "!!S.submitted && !S.cleared", "#submit"),
    Task("delete_milk", "list", "simple", "S.deleted.join() === 'Milk'", "#row-milk button"),
    Task("open_settings", "modal", "simple", "!!S.opened && !document.querySelector('#veil').hidden && !S.help", "#open"),
    Task("scroll_down", "scroll", "simple", "scrollY > 200", "body"),
    Task("red_blue", "list", "correction", "S.clicks.join() === 'blue' && !S.deleted.length", "#blue"),
    Task("milk_bread", "list", "correction", "S.deleted.join() === 'Bread'", "#row-bread button"),
    Task("alice_maria", "form", "correction", "document.querySelector('#name').value === 'Maria' && !S.submitted", "#name,label[for=name]"),
    Task("fill_form", "form", "multi", "S.submitted?.name === 'Maria' && S.submitted?.country === 'India' && S.submitted?.email === ''",
         "#name,#country,#submit,label[for=name],label[for=country]"),
    Task("notify_save", "modal", "multi", "S.saved?.notify === true && S.saved?.sound === false", "#open,#save,label:has(#notify)"),
    Task("eggs_green", "list", "multi", "S.deleted.join() === 'Eggs' && S.clicks.join() === 'green'", "#row-eggs button,#green"),
    Task("approve", "drift", "drift", "S.clicks.join() === 'approve'", "#approve"),
    Task("archive", "drift", "drift", "S.clicks.join() === 'archive'", "#archive"),
]

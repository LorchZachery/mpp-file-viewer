# Troubleshooting

## The file won't open

- **"it is protected with a password to open"**: someone who knows the password has to open it in Project and save a copy without one (File > Save As > Tools > General Options). The scripts don't break passwords. A "write reservation" password doesn't get in the way.
- **"saved by Project 98"**: open it in Project 2007 or another version that still reads Project 98 files and save it again, or try ProjectLibre.
- **"a zip", "a web page", "a PDF", "XML"**: the file has the wrong name or the download saved a sign-in page. For a zip, pass it to the script as `.zip`. For Project XML, open it in the target program directly.
- **"no project in it"**: some other programs also use `.mpp`. Ask where the file came from.
- **"damaged or cut short"**: copy or download it again. An .mpp attached to an email that is only a few KB is usually a link, not the file.

## Tasks look incomplete

- **Linked sub-projects** (a master plan that inserts other .mpp files): the sub-project shows as one row, because its tasks are in the other file. Convert that file too.
- **Hidden by a filter in Project**: the scripts list every task, so there can be more rows here than Project showed.
- **Blank rows** in the plan are skipped, so IDs can jump.
- **Fields that live on a server** (Enterprise custom fields from Project Server or Project Online) are only partly stored in the file and aren't read.

## Dates or numbers look off

- **Dates differ from another program**: the other program probably recalculated the plan. The scripts show what Project saved.
- **A finish date at 17:00 the day before**: a task that ends at the end of a working day finishes that evening, not the next morning.
- **Everything is 0% or cost 0**: the plan was never updated or has no rates. That's what the file says.
- **Custom columns called Text1, Number3**: files saved by Project 2000 to 2003 keep the column's own name in a place that isn't read; the values are right.
- **Rates**: the first rate of each resource is shown. Later rate changes and other rate tables aren't listed.

## The PDF

- **"characters outside Western European text"**: the built-in PDF writer only has Western letters. Install Chrome, Edge, Chromium or Brave and convert again; it's found automatically. The web page and Excel file are always complete.
- **Too small or too many pages**: use `--paper a3` or `--paper tabloid`, or print the web page after collapsing the phases you don't need.

## When this skill isn't enough

- **Editing with Gantt logic**: ProjectLibre (free, Windows, Mac, Linux) opens the `.xml`, and often the .mpp itself.
- **Saving back to .mpp**: only Microsoft Project does that. Open the `.xml` there and save.

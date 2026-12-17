# How to use Image Inspection

You give the program a photo of a warehouse, factory or road. It finds people and
vehicles, and tells you if someone should check the photo.

## 1. Start the program

Open a terminal in the `image-inspection-api` folder and run:

```bash
./start.sh
```

The first start installs everything, so it takes longer and needs internet. Wait for:

```text
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

Open **http://localhost:8000** in your browser. Keep the terminal open: closing it
stops the program. To stop it yourself, press **Ctrl+C** in the terminal.

## 2. Check a photo

1. Click **Choose a photo**, or drag a photo onto the box. It must be JPEG or PNG,
   up to 5 MB. There are 24 photos to try in `data/samples`.
2. Click **Check this photo**.
3. Read the coloured message above the photo.

| Message | Meaning |
|---|---|
| **No alert** (green) | No reason for someone to check it |
| **Needs checking** (orange) | More than 5 people, or a person and a vehicle together |
| **Checked** (blue-grey) | A person has already looked at it |

Two photos to try first:

| Photo | Expected result |
|---|---|
| `06_warehouse_tour.jpg` | **No alert**, 5 people |
| `13_site_workers_bus.jpg` | **Needs checking**, 10 people and a vehicle |

## 3. Understand the result

- Each thing that was found has a numbered box. The table uses the same numbers.
- A **green** box was found by the computer. An **orange** box was corrected by a person.
- **How sure** is the computer's own score. It is not a guarantee.
- **Show boxes** hides or shows the boxes, so you can see the original photo.

The computer misses people who are far away, hidden or bent over. Always look at the
photo too.

## 4. Set the minimum score

The bar under **What was found** sets how sure the computer must be. You set only the
minimum. The maximum is always 100%.

| Move the bar | What happens |
|---|---|
| Left (lower) | It finds more, but makes more mistakes |
| Right (higher) | It finds less, but makes fewer mistakes |

Press **Look again** to use the new value. Moving the bar alone changes nothing.
New photos always start with the normal value, 25%.

**Look again** keeps the names you corrected. Two things to know:

- Something you removed can come back.
- A photo marked **Checked** gets a new status, because its result has changed.

## 5. Correct a mistake

| Problem | What to do |
|---|---|
| The name is wrong | Pick the right name from the list in that row |
| There is nothing there | Click **Remove** in that row |

The number of people and the message update immediately. A **Checked** photo stays
**Checked**.

The page cannot add a person the computer missed. Lower the minimum score and look
again, or write it in the notes.

## 6. Finish the photo

- **Camera name** and **Notes** are optional. Click **Save camera and notes**.
  To read them later, click the photo in **Saved photos** and scroll down.
- Click **Mark as checked** when you are done.
- **Delete this photo** removes the photo and its result for good.

## 7. Find an old photo

Every photo stays in **Saved photos**. Use the list to show only one status, or open
**More filters** to search by what is in the photo, the number of people or the date.

**Download report (CSV)** saves the totals as a file you can open in Excel.

## 8. If something goes wrong

| What you see | What to do |
|---|---|
| The page does not open | Start the program again (step 1). It stops when the computer restarts. |
| "The program is not running" | Same as above |
| `address already in use` in the terminal | The program is already running. Open the page, or stop the old one with Ctrl+C. |
| "Only JPEG and PNG images are accepted." | Choose another file, or save it as JPEG |
| "The file is larger than 5 MB." | Make the photo smaller |
| "The image is corrupt and cannot be read." | The file is damaged. Choose another one. |
| A saved photo no longer shows | Its file was deleted from the `uploads` folder. Delete photos on the page, not in the folder. |
| The page looks old after an update | Restart the program, then refresh the page |

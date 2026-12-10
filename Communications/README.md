# Communications

## Send Midweek

`SendMidweek.py` sends our weekly Midweek email. It pulls this week's content (services, events, careers, classifieds) 
from the church website's Midweek API, builds the budget summary chart, and sends the result to everyone in the 
"Midweek Newsletter" involvement using an Unlayer email template.

### Installation
1.  Create a Python Script in TouchPoint's Special Content named `SendMidweek` and paste in `SendMidweek.py`.
2.  Create an Unlayer email template named `Midweek Template`. The script reads it by name, so renaming the template breaks the script.
3.  In the script, adjust the sender name and address, the website API URL, and the involvement used for the recipient list. 
    These are specific to our setup.

### Usage
Opening the script shows three links:

- **Send test email to myself** (`?to=self`) - sends only to the signed-in user. Start here.
- **Send test email to comms** (`?to=test`) - sends to a small, hardcoded list of communications staff.
- **Send Real thing** (`?to=actual`) - sends to the full Midweek Newsletter list.

The script also sends to the full list when it runs from the Morning Batch (`model.FromMorningBatch`), so be careful 
about adding or changing it there.

The weekly content (services, events, careers, classifieds, financial summary) is passed to the template as 
per-recipient data fields named `ThisWeek`, `Events`, `Careers`, `Classifieds`, and `FinancialSummary`.

### Link tagging
Comms staff shouldn't have to remember to add tracking parameters to links, so the script adds them. It reads the template's HTML and adds 
these parameters to every link to `tenth.org`, `www.tenth.org`, or `my.tenth.org`:

| Parameter      | Value                         |
|----------------|-------------------------------|
| `utm_source`   | `email`                       |
| `utm_medium`   | `email`                       |
| `utm_campaign` | `midweek-yyyy-mm-dd` (the day the email is sent) |
| `utm_content`  | `body`                        |

These links are left as they are:

- `mailto:`, `tel:`, `sms:`, and `#anchor` links
- links that contain a TouchPoint replacement code, such as `{unsubscribe}` or `{emailhref}`
- links that already contain any `utm_` parameter (in any capitalization)
- links to other websites

The hosts and the parameter values are constants near the top of the script.

### Subject line
The script tries to use the template's title as the subject. If it can't read it (which is expected for Unlayer templates), 
it uses `Midweek Update`.

### Known limitations
- If the template contains `{tracklinks}`, TouchPoint rewrites links for click tracking before this script's links are finalized. 
  Check how the two interact before using them together.
- There is no per-recipient identifier in links.

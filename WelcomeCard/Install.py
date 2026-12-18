# Pckgd
# Title: Welcome Card - Install
# Description: Sets up the scheduled tasks for the Welcome Card process flow.
# Updates from: GitHub/TenthPres/TouchPointScripts/WelcomeCard/Install.py
# Version: 1.2.0
# License: AGPL-3.0
# Author: James at Tenth

global model, Data, q

# ScheduledTasks runs every 15 minutes and branches on the corrected ScheduledTime ("HHMM") and
# model.DayOfWeek (0 = Sunday), so each task is added as one of those branches, inside the <pre> block.

batchContent = model.PythonContent('ScheduledTasks')

tasks = [
    ('MondayNoon',
     '''if ScheduledTime == "1200" and model.DayOfWeek == 1:  # M @ noon - Welcome Card volunteer emails
    Data.welcomeCardCaller = "MondayNoon"
    print model.CallScript('WelcomeCard')
'''),
    ('TuesdayMorning',
     '''if ScheduledTime == "0800" and model.DayOfWeek == 2:  # T @ 8am - Welcome Card visitor emails
    Data.welcomeCardCaller = "TuesdayMorning"
    print model.CallScript('WelcomeCard')
'''),
]

anchor = 'print "</pre>"'

for caller, block in tasks:
    if 'Data.welcomeCardCaller = "{}"'.format(caller) in batchContent:
        continue
    if anchor not in batchContent:
        print("Could not find the end of the ScheduledTasks output block; add the {} task by hand.".format(caller))
        continue
    batchContent = batchContent.replace(anchor, block + "\n" + anchor, 1)

model.WriteContentPython("ScheduledTasks", batchContent)

print("REDIRECT=https://my.tenth.org/")

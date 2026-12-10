DESKTOP CAT

A small desktop companion for Windows and Kubuntu X11.

Windows download (no GitHub account or Python required):
https://github.com/AnthonyVR/desktop-cat/releases/latest/download/DesktopCat-Windows.zip
Extract the ZIP, open the DesktopCat folder, then double-click DesktopCat.exe.

Developer build instructions: WINDOWS-BUILDS.txt.
Local source: install requirements.txt, then run python cat.py.
Use python cat.py --debug for detailed stats and animation controls.

Hold the left mouse button to pet him; smaller stroking movements are tolerated.
To pick him up, move at least 80 pixels away from the initial press.
Release to place him on the ground below the pointer. He keeps his previous pose
while carried and resumes that activity when dropped (including his remaining nap).
If moved away from food, he returns to the bowl before continuing to eat.
Feed shows a bowl at the cursor with a three-second countdown ring, then drops it
to the ground. The cat can approach and eat it after it lands.
Hide sends him running off the right edge, leaving part of his head and seated body
visible. Click that part or right-click and choose Show cat to bring him back. Hunger and attention keep
decreasing during active time; the existing mouse-inactivity pause still applies.
Food and mess stay saved and reappear when he returns. If he dies while hidden,
he reappears on-screen. Restarting the app also makes him visible again.
Age in the right-click menu counts distinct local calendar days with active play.
The first launch counts as day one; same-day restarts do not add another day.
Closed-app days and days spent entirely paused do not count. Hidden active time
does count, and age stops at death. Existing saves begin counting from this update.
He uses the litter tray every 2–4 active hours, waiting until he is free without
interrupting sleep, meals or play. The timer survives restarts and pauses with the game.

A bowl adds 25 fullness points if eaten completely. Offered below 100%, a meal
is limited to the amount needed to reach 110%, leaving any excess in the bowl.
When offered at 100% fullness
or above, he eats only one-third (about 8.3 points), leaving the rest visible.
He returns below 100% for another portion of up to one-third of a full bowl.
Leftovers and the remaining portion survive restarting the app.
Fullness from 90% through 110% gives maximum food comfort (100% happiness if
attention is also 100%). Food comfort falls gradually outside that range.
Sickness begins above 120%. Vomiting begins above 130%, after the existing
delay, removes 15 fullness points, and retains the short walk between episodes.

The Windows app is unsigned; Smart App Control may block it.

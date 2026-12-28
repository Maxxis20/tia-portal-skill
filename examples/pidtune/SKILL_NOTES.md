# What this example taught the skill

Nothing here has run on a CPU yet; items marked (CPU) wait for that. Not merged into `SKILL.md` yet.

1. **A curve on a Unified page without a data log.** A trend control shows what it saw while its screen was open. For a test of
   some minutes the CPU keeps the points, packs them into strings (two characters per point, 120 points per `String[240]`) and
   the page draws them with narrow rectangles from one timer: four tags instead of 480. (CPU: load time of 240 rectangles.)
2. **One pop-up for many instances**: hidden items hold the selection of the station, scripts build the tag names from the id.
   An IO field has a fixed tag: one field per instance at the same place, one set visible.
3. **Two styles**: every item registers its colours by name; the timer paints all of them again when the style changes and
   sets changing colours by name as well.
4. **Look at a page without a runtime**: `make_hmi.py --look` runs the page's own scripts against values of the offline runner
   and writes the result as .svg. It found bars that were too thick and a picture that did not show what its name said.
5. **A fixed tag name can be a trap in SCL**: `EN` in any letter case as a variable name is refused by TIA; the offline runner
   refuses it too.
6. **String characters by index** (`#s[#i] := INT_TO_CHAR(..)`): the string needs its full length first; a character past the
   current length is not written. In the runner since this example. (CPU)
7. **The tracking inputs of a controller have one owner.** With a tuner between, an interlock goes through the tuner.
8. **A lock between instances that cannot be left over**: every instance writes its own place on the bus in every call, and
   nobody else's.

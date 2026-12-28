/* Rouh's page, the genes for building Rouh faster: which there are, and the order they are set up in.
 *
 * Outside the chain, like app/build_flow.js, and imported by app.js after it. Night 57's four
 * (`rouh/build_more.py`), told which are on, with the workspace of Rouh's own code, in `#rouhBuildMore`:
 * - screen_errors: each script error of this page, and each request Rouh's server answered with a
 *   failure, is sent to the server, which hands the newest to the next run of Rouh's code.
 * - request_broke: a request Rouh's server answered with a failure (500 and over) is said once as a
 *   notice with Fix it (Start a run on Rouh's code, the request and its answer written) or Copy,
 *   saying what it was for, that it was not done, and whether that matters. One that met Rouh
 *   starting again after a change waits for it and is sent again, and is never offered Fix it.
 * - screen_trouble: What went wrong here (the menu's link presses `#screenTroubleBtn`) lists what
 *   this screen had go wrong since it was opened, with Fix them in one run and Copy the details.
 * - brief_check: under Start a run's brief, on Rouh's code, four marks of what a good brief says,
 *   each ticked as its words are typed.
 *
 * And night 58's four for building Rouh faster (`rouh/build_quick.py`), told which are on in
 * `#rouhBuildQuick`:
 * - socket_drops: a drop of the connection to Rouh with no restart behind it is listed in What went
 *   wrong here, and sent, once it is back, for the next run's brief.
 * - request_slow: a reading of Rouh's server that takes `SLOW_MS` or more is said once as a notice
 *   with Fix it: the server says which page, which call, where the time went and whether the fix is
 *   for every one of a kind or this page only (`POST /api/build-quick/slow`, `rouh/slow_reads.py`).
 * - screen_owner: Whose screen is this (the menu's link presses `#screenOwnerBtn`): the genes that
 *   make the screen you are on, their files, and Start a run on it.
 * - brief_where: Start a run on Rouh's code carries a line of where you were into its brief.
 *
 * And night 59's four (`rouh/build_swift.py`), told which are on in `#rouhBuildSwift`:
 * - brief_files: the server's only (a run's brief is given the files of the screen you were on).
 * - asset_broke: a stylesheet, script or picture of Rouh's own that did not load is said once, with
 *   Fix it.
 * - screen_changes: When did this screen change (the menu's link presses `#screenChangesBtn`): the
 *   newest changes to the screen's files, with Start a run on it.
 * - brief_steps: Start a run on Rouh's code carries the last screens opened and buttons pressed.
 *
 * Nights 60 to 69 added more, each night's told in its own module of the server: `rouh/build_keen.py`,
 * `build_brisk.py`, `build_nimble.py`, `build_deft.py`, `build_sure.py`, `build_tidy.py`,
 * `build_fine.py`, `build_neat.py`, `build_crisp.py` and `build_sharp.py`.
 *
 * Each gene's code is in one of these, by what it is about, and has one `setUp...` function there:
 * - app/build_more_shared.js: which genes are on, counting their use, naming a part of the screen,
 *   and the rows and words they add to Start a run.
 * - app/build_more_watch.js: what went wrong on this screen, whose screen it is and when it changed.
 * - app/build_more_requests.js: requests that failed or were slow, and files that did not load.
 * - app/build_more_brief.js: what is offered for, and written into, Start a run's brief.
 * - app/build_more_marks.js: pointing at a part of the screen, marking it, or changing it in place.
 * - app/build_more_checks.js: the checks of the screen behind that Start a run has a button for.
 * - app/build_more_measure.js: faults the screen finds in itself as it is used, and says once.
 */
import {
  setUpScreenErrors, setUpScreenTrouble, setUpSocketDrops, setUpScreenOwner, setUpScreenChanges
} from 'app/build_more_watch.js';
import {
  setUpRequestBroke, setUpAsked, setUpRequestSlow, setUpAssetBroke, setUpRequestsCheck
} from 'app/build_more_requests.js';
import {
  setUpBriefCheck, setUpBriefWhere, setUpBriefSteps, setUpBriefConsole, setUpBriefNotices, setUpBriefView,
  setUpBriefLook, setUpBriefKept, setUpBriefOff, setUpUsualLines, setUpBriefVersion, setUpAtFiles,
  setUpBriefStuck, setUpBangGenes, setUpBriefProblems, setUpCaretChanges
} from 'app/build_more_brief.js';
import {
  setUpPointAt, setUpSelectFix, setUpAltFix, setUpTouchFix, setUpMarkMany, setUpWordsEdit, setUpNudgePart
} from 'app/build_more_marks.js';
import {
  setUpScreenCheck, setUpPressCheck, setUpKeysCheck, setUpWordsCheck, setUpFocusCheck, setUpColourCheck,
  setUpTypeCheck, setUpHeadingCheck
} from 'app/build_more_checks.js';
import {
  setUpWideScreen, setUpFaintText, setUpCutWords, setUpSquashedPics, setUpScreenJunk, setUpTextOverlap,
  setUpDeadPress, setUpJumpyScreen, setUpHeavyScreen, setUpBigPictures
} from 'app/build_more_measure.js';

// The order is what a person sees and what a press meets: each row goes in under the brief above the one
// before it, listeners on the same press or on the brief's sending are heard in the order they were
// added, and each wrap of the browser's fetch goes round the one before. A new gene goes at the end.
setUpScreenErrors();
setUpRequestBroke();
setUpScreenTrouble();
setUpBriefCheck();
setUpSocketDrops();
setUpAsked();
setUpRequestSlow();
setUpScreenOwner();
setUpBriefWhere();
setUpAssetBroke();
setUpScreenChanges();
setUpBriefSteps();
setUpBriefConsole();
setUpWideScreen();
setUpPointAt();
setUpSelectFix();
setUpBriefNotices();
setUpFaintText();
setUpScreenCheck();
setUpAltFix();
setUpCutWords();
setUpPressCheck();
setUpTouchFix();
setUpBriefView();
setUpSquashedPics();
setUpKeysCheck();
setUpMarkMany();
setUpBriefLook();
setUpScreenJunk();
setUpWordsCheck();
setUpWordsEdit();
setUpBriefKept();
setUpTextOverlap();
setUpFocusCheck();
setUpNudgePart();
setUpBriefOff();
setUpDeadPress();
setUpColourCheck();
setUpUsualLines();
setUpBriefVersion();
setUpJumpyScreen();
setUpRequestsCheck();
setUpAtFiles();
setUpBriefStuck();
setUpHeavyScreen();
setUpTypeCheck();
setUpBangGenes();
setUpBriefProblems();
setUpBigPictures();
setUpHeadingCheck();
setUpCaretChanges();

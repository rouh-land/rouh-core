/* What the page's other scripts put on window for app.js, and what app.js puts
 * there for them, for the type checker (tools/typecheck). Never loaded by a
 * browser: a .d.ts file is types and nothing else. */

interface Window {
  /** Measure a box by its own width and write the lines it is past on it as `data-cq` (app/helpers.js, `cqWatch`). */
  RouhCq?: (box: Element, name: string) => void;
  /** Set by Rouh for Mac (0.5.17 and later) on every page of its window: that the page is in the Mac app, what
      macOS last said of the microphone (`allowed`, `denied`, `restricted`, or '' before it was asked), and the
      one thing the page may ask of it, opening System Settings at the microphone. */
  rouhForMac?: { app: string; version: string; mic: string; openMicrophoneSettings: () => boolean };
  /** The glass orb's own settings as the server kept them (app/socket.js), and the call that takes them (app/orb3d.js). */
  rouhOrb3dServer?: any;
  orb3dFromServer?: (cfg: any) => void;
  /** Another Rouh is at work in a live space with this one (Rouh Link): the orb's second colour. */
  rouhPartnerAtWork?: { on: boolean; who: string[] };
  /** What can wait until the conversation is on the screen, and the call that lets it go (index.html). */
  rouhLater: (fn: () => void) => void;
  /** Notices put away on any device (seen_once.js, `rouh/seen_once.py`). */
  rouhSeenOnce?: { has: (name: string) => boolean; tell: () => void };
  rouhLaterGo: () => void;
  /** When a page was last put on the screen (`showLayer`), for the slow-screen notice. */
  rouhAskedAt?: number;
  /** Every sidebar number read again (`countsLoad`, app/runs.js, `rouh/sidebar_counts.py`). */
  rouhCounts?: () => Promise<void>;
  /** The composer's code has run, and Send was pressed before it had (index.html). */
  rouhComposer: boolean;
  /** Every script of the page has run (index.html). */
  rouhScriptsRan: boolean;
  rouhSendPressed: boolean;
  /** Every module of the page has run (app.js): the head of index.html watches for it. */
  rouhStarted?: boolean;
  /** Fork pressed or keyed in the main box, through the form's submit (`forkSubmit`, app/controls.js). */
  rouhForkSubmit?: () => void;
  /** Hosts app.js hands the pages it frames (app/runs.js). */
  RouhControlHost: Record<string, any>;
  RouhSynapseHost: Record<string, any>;
  RouhBriefHost: Record<string, any>;
  RouhHeartbeatHost: Record<string, any>;
  RouhBeatsHost: Record<string, any>;
  /** What statspage.js is handed: which of its tabs shows, for the address. */
  RouhStatsHost: Record<string, any>;
  /** The page's event tracker (track.js): `RouhTrack.event(name, fields)`. */
  RouhTrack?: any;
  RouhWorkHost: Record<string, any>;
  RouhDecisionsHost: Record<string, any>;
  RouhActionsHost: Record<string, any>;
  RouhHandholdingHost: Record<string, any>;
  RouhDotWhy?: () => string;
  RouhGuideTopics?: () => {n: number, title: string, done: number, all: number, here: boolean, href: string}[];
  RouhReceiptsHost: Record<string, any>;
  RouhWatchHost: Record<string, any>;
  RouhAppsHost: Record<string, any>;
  RouhHomeHost: Record<string, any>;
  RouhMusicHost: Record<string, any>;
  RouhIdeasHost: Record<string, any>;
  RouhGreetingsHost: Record<string, any>;
  RouhTravelHost: Record<string, any>;
  RouhRmailHost: Record<string, any>;
  /** Night 79's genes (`rouh/first_known.py`), set by app/new_here.js. */
  /** Night 81's genes (`rouh/first_handy.py`), set by app/new_here.js. */
  RouhHandy?: { on(name: string): boolean; used(name: string, event: string, detail?: string): void;
    fileOnce(list: File[], had: any[], then: (keep: File[]) => void): boolean;
    draftMark(top: HTMLElement, row: HTMLElement, id: string): void; money(box: HTMLElement, chat: string): void };
  /** Night 82's genes (`rouh/first_smooth.py`), set by app/new_here.js; app/cardblocks.js and app/transcript.js ask. */
  RouhSmooth?: { on(name: string): boolean; used(name: string, event: string, detail?: string): void;
    rich(b: HTMLElement, text: string): Promise<void> | null };
  /** Night 83's genes (`rouh/first_exact.py`), set by app/new_here.js; app/cardblocks.js and app/transcript.js ask. */
  RouhExact?: { on(name: string): boolean; used(name: string, event: string, detail?: string): void;
    before(src: string, inline: (s: string) => string): { src: string, after(html: string): string } | null;
    columns(rule: string[], rows: string[][]): string[]; filled(body: any, words: string): string };
  /** Words put back in the box by the Up arrow, set by app/first_week.js. */
  RouhRecalled?: (text: string) => void;
  /** Night 84's genes (`rouh/first_true.py`), set by app/new_here.js; app/cardblocks.js, app/transcript.js and app/chathome.js ask. */
  /** A newcomer's first hour (app/new_here.js, `rouh/first_hour.py`). */
  RouhHour?: { command(b: Element, text: string): string; blanks(b: Element, text: string): void; reads(tokens: number): number };
  /** Set-ups and answers a newcomer can rely on (app/new_here.js, `rouh/first_fair.py`). */
  RouhFair?: { on(name: string): boolean };
  /** Set-ups where they are easiest, and answers held to what was asked (app/new_here.js, `rouh/first_apt.py`). */
  RouhApt?: { on(name: string): boolean; used(name: string, event: string, detail?: string): void };
  /** Answers that heed what was said, and sums as you type (app/new_here.js, `rouh/first_heed.py`). */
  RouhHeed?: { on(name: string): boolean; used(name: string, event: string, detail?: string): void };
  /** The files somebody has: what is in one said on its chip, one given before found by @, and read in Rouh
   * (app/new_here.js, `rouh/first_files.py`). */
  RouhFiles?: { on(name: string): boolean; facts(a: any, draw: () => void): void };
  RouhTrue?: { on(name: string): boolean; used(name: string, event: string, detail?: string): void; note(kind: string, body: string): string;
    sameName(row: HTMLElement, b: HTMLElement, c: any): HTMLElement | null };
  /** Printing, and saving a file, where the window can do neither (app/new_here.js). */
  RouhPaper: { must(): boolean; chat(id: string, title: string, done?: () => void): void;
    part(node: HTMLElement, title: string): void; page(html: string, title: string): void;
    file(href: string, name: string): void; open(href: string, name: string): void };
  RouhSettled?: { on(name: string): boolean; used(name: string, event: string, detail?: string): void };
  /** Ask Rouh's bar (app/ask_box.js); Rouh for Mac hands its key on through it. */
  RouhAsk?: { toggle(): boolean, go(path: string): boolean };
  RouhKnown?: { on(name: string): boolean; used(name: string, event: string, detail?: string): void; name(id: string, name: string): string; busySince(id: string, busy: boolean): number; answering(): boolean };
  RouhInstrHost: Record<string, any>;
  RouhApprovalsHost: Record<string, any>;
  RouhSourcesHost: Record<string, any>;
  /** Live's layer, for `link/live.js` and an embedded live space (`link/inrouh.js`). */
  RouhLiveHost: Record<string, any>;
  RouhEvolutionHost: Record<string, any>;
  RouhThoughtsHost: Record<string, any>;
  /** What `noticespage.js` is handed by app/runs.js (close, moved) and app/notices.js. */
  RouhNoticesHost: Record<string, any>;
  RouhNoticesKit: Record<string, any>;
  RouhBoxHost: Record<string, any>;
  RouhGenesHost: Record<string, any>;
  /** The pages themselves, once controlroom.js, synapse.js and briefpage.js have run. */
  RouhControl?: any;
  /** Gene therapy's drawer, filled by Rouh's own pages (gene_therapy.js `gtHandOver`): Trials' "Send as feedback". */
  RouhFeedback?: { fill: (body: string, shots: string[], opts?: { edit?: boolean, onSent?: (feedback: any) => void }) => Promise<any> };
  RouhGeneTherapy?: { fill: (body: string, shots: string[], opts?: { edit?: boolean, onSent?: (feedback: any) => void }) => Promise<any> };
  RouhSynapse?: any;
  /** Also known as: one person's identifiers, linked and unlinked, on the contact card and in Synapse
   *  (personlinks.js, rouh/synapse/aka.py). */
  RouhPersonLinks?: { section(opts: Record<string, any>): HTMLElement & { __said(why: string): void } };
  /** A person's email addresses as one list (personaddresses.js, rouh/person_addresses.py). */
  RouhAddresses?: { list(opts: Record<string, any>): HTMLElement & { __redraw(data?: any): void } };
  /** A contact's relationships with other contacts and with the person (personrelations.js, rouh/relationships.py). */
  RouhRelations?: { list(opts: { data: any; name?: string; editable?: boolean }): HTMLElement };
  RouhBrief?: any;
  RouhHeartbeat?: any;
  RouhBeats?: any;
  RouhPayments?: any;
  RouhShipping?: any;
  RouhServices?: any;
  /** Settings, Stats, and the counting of presses in the navigation (statspage.js). */
  RouhStats?: any;
  RouhKeeps?: any;
  RouhBackups?: any;
  /** Anatomy, Behaviour, Permission gates (gatespage.js). */
  RouhGates?: any;
  RouhPermissions?: any;
  RouhSignups?: any;
  RouhBirth?: any;
  /** Rouh Land Account, Your profile, and the Gene Pool's standing card (landaccountpage.js). */
  RouhLandAccount?: any;
  RouhPoolStand?: any;
  /** Anatomy, You, Account, and a guest's way back in on their contact card (signinpage.js). */
  RouhSignIn?: any;
  RouhCloudflare?: any;
  RouhKeys?: any;
  RouhChatApps?: any;
  RouhPhone?: any;
  RouhChanges?: any;
  RouhSlack?: any;
  RouhHue?: any;
  RouhTeams?: any;
  RouhCalls?: any;
  RouhMail?: any;
  RouhDreame?: any;
  RouhDevices?: any;
  RouhRobot?: any;
  RouhMcp?: any;
  RouhAddConnection?: any;
  RouhSkills?: any;
  /** Settings, Chief of Staff (chiefpage.js). */
  RouhChief?: any;
  /** Mini Me's ring, for its page (app/chief.js, chiefpage.js). */
  RouhRing?: (score: number | null | undefined, size?: '' | 'big' | 'small') => HTMLElement;
  /** Anatomy, Behaviour, Draft edits (draftedits.js). */
  RouhDraftEdits?: any;
  RouhHelpTexts?: any;
  RouhSilos?: any;
  /** Rouh Land Account, Gene Pool: shared genes from a registry, and the lab (genespage.js). */
  RouhGenes?: any;
  /** The navigation's links drawn again from the server after a gene's switch (app/navgroups.js). */
  RouhNav?: { refresh(): Promise<void>; route(id: string): string };
  RouhWork?: any;
  RouhQuests?: any;
  /** The Decisions page, and the one drawing of a decision (decisionspage.js, decision.js). */
  RouhDecisions?: any;
  RouhActions?: any;
  /** Handholding, the guided way into Rouh (handholdingpage.js). */
  RouhHandholding?: any;
  /** What a thing says about itself, and the whole of a name cut short (press.js). */
  RouhAbout?: { words(n: Element | null, touch?: boolean): string; cut(n: Element | null): string };
  /** How the machine is doing now, in words (app/orb.js). */
  RouhOrbSays?: () => string;
  /** The help icons beside Rouh's own words (app/help_spots.js): whether they are on, and drawing them again. */
  RouhHelpSpots?: { on: boolean; sync(): void };
  RouhHoldHelp?: { on: boolean; explain(t: Element): void; audit(all?: boolean): { name: string; at: string; tip: string; shown: boolean }[]; menus(all?: boolean): string[];
    words(key: string, got: { say?: string; line?: string }): void };
  /** The Receipts page (receiptspage.js). */
  RouhReceipts?: any;
  /** The Watch list page (watchlistpage.js). */
  RouhWatch?: any;
  /** The Apps page (appspage.js). */
  RouhApps?: any;
  /** The Home page (homepage.js), and the sections each kind of device adds to it. */
  RouhHome?: any;
  /** The Music page (musicpage.js). */
  RouhMusic?: any;
  /** Birthdays and name days (greetingspage.js). */
  RouhGreetings?: any;
  /** Travel, a packing list for each trip (travelpage.js). */
  RouhTravel?: any;
  /** The Ideas page (ideaspage.js). */
  RouhIdeas?: any;
  /** Rmail (rmailpage.js). */
  RouhRmail?: any;
  RouhHomeSections?: any[];
  RouhInstr?: any;
  /** The Mail approvals page, under Now (approvalspage.js). */
  RouhApprovals?: any;
  RouhSources?: any;
  RouhEvolution?: any;
  /** The Thoughts page (thoughtspage.js). */
  RouhThoughts?: any;
  /** The page of every notification (`noticespage.js`): shown, hidden, moved, query. */
  RouhNoticesPage?: any;
  /** Opens the phone app's own Face ID sheet on a path; false where there is none (app/notices.js). */
  RouhPhoneSheet?: (path: string) => boolean;
  /** Live (`link/live.js`). */
  RouhLive?: any;
  /** The Box page (boxpage.js). */
  RouhBox?: any;
  RouhDecision?: any;
  /** Rouh offline: the outbox and this device's copy (app/offline.js), for decision.js. */
  RouhOffline?: any;
  RouhOfflinePanel?: any;
  RouhAnatomy?: any;
  /** What the tests reach (app/gene_therapy.js). */
  __rouh: Record<string, any>;
  /** The column widths, from the console (app/controls.js). */
  setCols: (want?: any) => any;
  /** xterm.js and its fit add-on, plain scripts loaded before app.js. */
  Terminal?: any;
  FitAddon?: any;
  /** Safari before 14.1. */
  webkitAudioContext?: typeof AudioContext;
  /** The canvas's page drawn again from the server (app/runs.js), for demo mode (app/demo.js). */
  rouhCanvasRedraw?: () => void;
  /** The emoji picker (taskicon.js, a plain script), opened for a chat's icon (app/chats.js). */
  RouhTaskIcon?: {
    pick(anchor: Element, how: { label?: string; pick: (emoji: string, done: (error?: string) => void) => void }): void;
    isOpenFor(anchor: Element): boolean;
  };
}

/** The one three-dot menu (menu.js, a plain script loaded before app.js). */
declare var RouhMenu: {
  dress(root?: ParentNode): void;
  label(item: Element | null, text: string): void;
  icon(item: Element | null, name: string): void;
  items(menu: Element): HTMLElement[];
  first(menu: Element): void;
  keys(menu: Element, e: KeyboardEvent): boolean;
  place(menu: HTMLElement, anchor: Element, how?: string): void;
  bind(button: Element | null, menu: Element | null, opts?: any): any;
  /** One of the menus' icons, drawn in the colour of the words around it. */
  svg(name: string): SVGElement;
};

/* The page keeps a little of its own state on the elements it draws, under
 * names that start with two underscores (`node.__reset`, `frame.__said`), so
 * that state goes when the element does. */
interface Element {
  [expando: `__${string}`]: any;
}


/* A frame on the canvas remembers which load of it is the newest and which
 * workspace page it is showing (`frameLoad` in app/cards.js), and the last
 * request of its page's own settings, which the next one waits on (`stateRelay`). */
interface HTMLIFrameElement {
  rouhLoad?: number;
  rouhAt?: string;
  rouhState?: Promise<unknown>;
}

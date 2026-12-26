// The hands of tests/install/mac_install.py on a Mac of GitHub's: reads and works one app's windows through macOS's
// accessibility. What to do comes on standard input, one word a line, so a secret is never an argument of a program:
//   see            every control of the app, one a line (never what a password box holds)
//   find WORDS     "yes" when a control or a text holds the words
//   press WORDS    presses the first button, link or choice that holds them
//   type BOX TEXT  puts the text into the box with that name
//   click X Y      the mouse, for macOS's own question, which is in no app
// It answers "done", "yes", or why not.
import ApplicationServices
import AppKit

let input = String(data: FileHandle.standardInput.readDataToEndOfFile(), encoding: .utf8)!.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
func end(_ s: String) -> Never { print(s); exit(0) }
func get(_ e: AXUIElement, _ k: String) -> AnyObject? { var v: AnyObject?; return AXUIElementCopyAttributeValue(e, k as CFString, &v) == .success ? v : nil }
func words(_ e: AXUIElement) -> String { ["AXTitle", "AXDescription", "AXValue", "AXLabel", "AXPlaceholderValue"].compactMap { get(e, $0) as? String }.filter { !$0.isEmpty }.joined(separator: " | ") }
func role(_ e: AXUIElement) -> String { get(e, "AXRole") as? String ?? "" }
func click(_ p: CGPoint) {
    for t in [CGEventType.mouseMoved, .leftMouseDown, .leftMouseUp] {
        CGEvent(mouseEventSource: nil, mouseType: t, mouseCursorPosition: p, mouseButton: .left)?.post(tap: .cghidEventTap); usleep(60_000)
    }
}
func middle(_ e: AXUIElement) -> CGPoint? {
    guard let p = get(e, "AXPosition"), let s = get(e, "AXSize") else { return nil }
    var at = CGPoint.zero, size = CGSize.zero
    AXValueGetValue(p as! AXValue, .cgPoint, &at); AXValueGetValue(s as! AXValue, .cgSize, &size)
    return CGPoint(x: at.x + size.width / 2, y: at.y + size.height / 2)
}
let act = input.first ?? "", one = input.count > 1 ? input[1] : ""
if act == "click" { click(CGPoint(x: Double(one)!, y: Double(input[2])!)); end("done") }
guard AXIsProcessTrusted() else { end("macOS does not let this read other apps") }
guard let app = NSWorkspace.shared.runningApplications.first(where: { $0.bundleIdentifier == "it.rouh.mac" }) else { end("the app is not running") }
app.activate()
let root = AXUIElementCreateApplication(app.processIdentifier)
var all: [AXUIElement] = []
func walk(_ e: AXUIElement, _ depth: Int) {
    all.append(e)
    if depth < 40 { for c in get(e, "AXChildren") as? [AXUIElement] ?? [] { walk(c, depth + 1) } }
}
for w in get(root, "AXWindows") as? [AXUIElement] ?? [] { walk(w, 0) }
let boxes = ["AXTextField", "AXSecureTextField", "AXTextArea"], buttons = ["AXButton", "AXLink", "AXRadioButton", "AXCheckBox"]
func secure(_ e: AXUIElement) -> Bool { get(e, "AXSubrole") as? String == "AXSecureTextField" || role(e) == "AXSecureTextField" }
switch act {
case "see": end(all.map { role($0) + " " + (secure($0) ? "(a password box)" : words($0)) }.joined(separator: "\n"))
case "find": end(all.contains { words($0).contains(one) } ? "yes" : "not there, among \(all.count)")
case "press":
    guard let b = all.first(where: { buttons.contains(role($0)) && words($0).contains(one) }) else { end("not there, among \(all.count)") }
    guard get(b, "AXEnabled") as? Bool != false else { end("it cannot be pressed yet") }
    AXUIElementPerformAction(b, "AXScrollToVisible" as CFString)
    end(AXUIElementPerformAction(b, "AXPress" as CFString) == .success ? "done" : "the press was not taken")
case "type":
    guard let i = all.firstIndex(where: { boxes.contains(role($0)) && words($0).contains(one) }) ?? all.firstIndex(where: { boxes.contains(role($0)) && secure($0) && one == "secure" }) else { end("no such box, among \(all.count)") }
    AXUIElementPerformAction(all[i], "AXScrollToVisible" as CFString)
    AXUIElementSetAttributeValue(all[i], "AXFocused" as CFString, kCFBooleanTrue)
    if let p = middle(all[i]) { usleep(200_000); click(p) }
    usleep(300_000)
    func key(_ code: CGKeyCode, _ flags: CGEventFlags = [], _ text: String? = nil) {
        for down in [true, false] {
            guard let e = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: down) else { continue }
            e.flags = flags
            if let text { let u = Array(text.utf16); e.keyboardSetUnicodeString(stringLength: u.count, unicodeString: u) }
            e.post(tap: .cghidEventTap); usleep(8_000)
        }
    }
    key(0, .maskCommand); usleep(100_000); key(51); usleep(100_000)
    for c in (input.count > 2 ? input[2] : "") { key(0, [], String(c)) }
    usleep(300_000)
    end(secure(all[i]) || (get(all[i], "AXValue") as? String ?? "") == input[2] ? "done" : "the box did not take it")
default: end("what?")
}

// The mouse, for scripts/ask-proof.py: click X Y, hold X Y TO-X TO-Y (picked up and held over a place), drop X Y;
// and for scripts/send-proof.py: right X Y.
import CoreGraphics
import Foundation

let a = CommandLine.arguments, n = a.dropFirst(2).compactMap(Double.init)
func send(_ t: CGEventType, _ x: Double, _ y: Double) {
    CGEvent(mouseEventSource: nil, mouseType: t, mouseCursorPosition: CGPoint(x: x, y: y), mouseButton: .left)?.post(tap: .cghidEventTap)
    usleep(40_000)
}
switch a[1] {
case "click": send(.mouseMoved, n[0], n[1]); send(.leftMouseDown, n[0], n[1]); send(.leftMouseUp, n[0], n[1])
case "right":
    send(.mouseMoved, n[0], n[1])
    for t in [CGEventType.rightMouseDown, .rightMouseUp] {
        CGEvent(mouseEventSource: nil, mouseType: t, mouseCursorPosition: CGPoint(x: n[0], y: n[1]), mouseButton: .right)?.post(tap: .cghidEventTap)
        usleep(40_000)
    }
case "hold":
    send(.mouseMoved, n[0], n[1]); send(.leftMouseDown, n[0], n[1]); usleep(300_000)
    for i in 1...30 { let f = Double(i) / 30; send(.leftMouseDragged, n[0] + (n[2] - n[0]) * f, n[1] + (n[3] - n[1]) * f) }
    usleep(500_000)
default: send(.leftMouseDragged, n[0], n[1]); send(.leftMouseUp, n[0], n[1])
}

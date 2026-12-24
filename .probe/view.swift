// view.swift MODE LOG TEXT: a window whose view takes text as winit's does, in several variants, and
// writes down what the input method asks for. TEXT holds what stands in the view.
import AppKit

let mode = CommandLine.arguments[1], logPath = CommandLine.arguments[2], textPath = CommandLine.arguments[3]
FileManager.default.createFile(atPath: logPath, contents: nil)
let file = FileHandle(forWritingAtPath: logPath)!
let began = ProcessInfo.processInfo.systemUptime
func say(_ s: String) {
    file.write(String(format: "%8.3f %@\n", ProcessInfo.processInfo.systemUptime - began, s).data(using: .utf8)!)
}
let missing = NSRange(location: NSNotFound, length: 0)

class TextInput: NSView, NSTextInputClient {
    var text = "", marked = "", inKey = false, called = false
    let caret = mode != "plain"
    override var acceptsFirstResponder: Bool { true }
    override func becomeFirstResponder() -> Bool { say("becomeFirstResponder"); return true }
    override func draw(_ r: NSRect) { NSColor.textBackgroundColor.setFill(); r.fill() }
    func store() { try? (text + marked).write(toFile: textPath, atomically: true, encoding: .utf8); say("now \(text)[\(marked)]") }
    override func mouseDown(with e: NSEvent) {
        say("mouseDown, the context is \(NSTextInputContext.current === inputContext ? "current" : "not current"), source \(inputContext?.selectedKeyboardInputSource ?? "none")")
        if mode == "activate" { inputContext?.activate() }
        if mode == "again" { inputContext?.deactivate(); inputContext?.activate() }
        if mode == "coordinates" { inputContext?.invalidateCharacterCoordinates() }
    }
    override func keyDown(with e: NSEvent) {
        say("keyDown \(e.characters ?? "") \(e.keyCode)")
        inKey = true; called = false
        interpretKeyEvents([e])
        inKey = false
        say("keyDown over, called back \(called)")
    }
    func string(_ s: Any) -> String { (s as? NSAttributedString)?.string ?? (s as? String) ?? "" }
    func insertText(_ s: Any, replacementRange r: NSRange) {
        called = true
        say("insertText \(string(s)) \(r) in the key press \(inKey)")
        if r.location != NSNotFound, caret {
            let all = NSMutableString(string: text); if NSMaxRange(r) <= all.length { all.replaceCharacters(in: r, with: "") }
            text = all as String
        }
        marked = ""; text += string(s); store()
    }
    func setMarkedText(_ s: Any, selectedRange: NSRange, replacementRange r: NSRange) {
        called = true
        say("setMarkedText \(string(s)) \(selectedRange) \(r) in the key press \(inKey)")
        marked = string(s); store()
    }
    func unmarkText() { called = true; say("unmarkText"); text += marked; marked = ""; store() }
    func hasMarkedText() -> Bool { say("hasMarkedText \(!marked.isEmpty)"); return !marked.isEmpty }
    func markedRange() -> NSRange {
        let r = marked.isEmpty ? missing : NSRange(location: caret ? (text as NSString).length : 0, length: (marked as NSString).length)
        say("markedRange \(r)"); return r
    }
    func selectedRange() -> NSRange {
        let r = caret ? NSRange(location: ((text + marked) as NSString).length, length: 0) : missing
        say("selectedRange \(r)"); return r
    }
    func validAttributesForMarkedText() -> [NSAttributedString.Key] {
        say("validAttributes")
        return mode == "attributes" ? NSTextView().validAttributesForMarkedText() : []
    }
    func attributedSubstring(forProposedRange r: NSRange, actualRange: NSRangePointer?) -> NSAttributedString? {
        say("attributedSubstring \(r)")
        let all = (text + marked) as NSString
        guard caret, r.location < all.length else { return nil }
        let actual = NSRange(location: r.location, length: min(r.length, all.length - r.location)); actualRange?.pointee = actual
        return NSAttributedString(string: all.substring(with: actual))
    }
    func characterIndex(for p: NSPoint) -> Int { 0 }
    func firstRect(forCharacterRange r: NSRange, actualRange: NSRangePointer?) -> NSRect {
        say("firstRect \(r)"); return window!.convertToScreen(convert(NSRect(x: 20, y: 20, width: 1, height: 18), to: nil))
    }
    override func doCommand(by s: Selector) { called = true; say("doCommand \(s)") }
}

// AppKit's own, for comparison.
class Own: NSTextView {
    override func keyDown(with e: NSEvent) { say("keyDown \(e.characters ?? "")"); super.keyDown(with: e); say("keyDown over") }
    override func insertText(_ s: Any, replacementRange r: NSRange) { say("insertText \(s) \(r)"); super.insertText(s, replacementRange: r); store() }
    override func setMarkedText(_ s: Any, selectedRange a: NSRange, replacementRange r: NSRange) { say("setMarkedText \((s as? NSAttributedString)?.string ?? s) \(r)"); super.setMarkedText(s, selectedRange: a, replacementRange: r); store() }
    override func unmarkText() { say("unmarkText"); super.unmarkText(); store() }
    func store() { try? string.write(toFile: textPath, atomically: true, encoding: .utf8); say("now \(string)") }
}

class Delegate: NSObject, NSApplicationDelegate, NSWindowDelegate {
    func windowDidBecomeKey(_ n: Notification) { say("window is key") }
    func windowDidResignKey(_ n: Notification) { say("window isn't key") }
    func applicationDidBecomeActive(_ n: Notification) { say("app is active") }
}
let app = NSApplication.shared, delegate = Delegate()
app.setActivationPolicy(.regular); app.delegate = delegate
let window = NSWindow(contentRect: NSRect(x: 200, y: 200, width: 500, height: 300), styleMask: [.titled, .closable], backing: .buffered, defer: false)
window.delegate = delegate; window.title = "cold \(mode)"
let content: NSView = mode == "own" ? Own(frame: NSRect(x: 0, y: 0, width: 500, height: 300)) : TextInput(frame: NSRect(x: 0, y: 0, width: 500, height: 300))
window.contentView = content; window.makeFirstResponder(content); window.makeKeyAndOrderFront(nil)
if #available(macOS 14, *) { app.activate() } else { app.activate(ignoringOtherApps: true) }
NotificationCenter.default.addObserver(forName: NSTextInputContext.keyboardSelectionDidChangeNotification, object: nil, queue: .main) { _ in say("keyboard selection changed to \(NSTextInputContext.current?.selectedKeyboardInputSource ?? "none")") }
app.run()

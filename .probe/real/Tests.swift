// The app itself in a simulator, with real touches. Slint draws its own parts, so they are found by their place,
// and UIKit's menus, alerts and keyboard by their name.
import UIKit
import XCTest

class RealCase: XCTestCase {
    let env = ProcessInfo.processInfo.environment
    var out: String { env["OUT"]! }
    let app = XCUIApplication(bundleIdentifier: "com.flectar.mail")
    /// The screen's size as the app was started, held upright.
    var wide: CGFloat = 393, high: CGFloat = 852

    func note(_ s: String) {
        let line = "\(s)\n", path = out + "/log.txt"
        if let h = FileHandle(forWritingAtPath: path) { h.seekToEndOfFile(); h.write(line.data(using: .utf8)!); try? h.close() } else { try? line.write(toFile: path, atomically: false, encoding: .utf8) }
    }
    func say(_ good: Bool, _ s: String) { note("\(good ? "OK " : "NO ") \(s)") }
    func screen(_ x: CGFloat, _ y: CGFloat) -> XCUICoordinate { app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: x, dy: y)) }
    /// A place on the screen. One below zero counts from the screen's end.
    func tap(_ x: CGFloat, _ y: CGFloat, wait: TimeInterval = 1.2) { screen(x < 0 ? wide + x : x, y < 0 ? high + y : y).tap(); pause(wait) }
    func hold(_ x: CGFloat, _ y: CGFloat, for time: TimeInterval = 1.6) { screen(x, y).press(forDuration: time); pause(1.2) }
    func pause(_ s: TimeInterval) { Thread.sleep(forTimeInterval: s) }
    func shot(_ name: String) { try? XCUIScreen.main.screenshot().pngRepresentation.write(to: URL(fileURLWithPath: out + "/\(name).png")) }
    /// The same, to compare with another one.
    func see(_ name: String) -> UIImage { let now = XCUIScreen.main.screenshot(); try? now.pngRepresentation.write(to: URL(fileURLWithPath: out + "/\(name).png")); return now.image }
    /// How far two pictures of the screen are apart, from 0 to 1, without the status bar and its clock.
    func apart(_ a: UIImage, _ b: UIImage) -> Double {
        func points(_ image: UIImage) -> [UInt8] {
            let w = 98, h = 212
            var data = [UInt8](repeating: 0, count: w * h * 4)
            data.withUnsafeMutableBytes { room in
                let c = CGContext(data: room.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
                if let picture = image.cgImage { c?.draw(picture, in: CGRect(x: 0, y: 0, width: w, height: h)) }
            }
            return Array(data[(w * 4 * 16)...])
        }
        let p = points(a), q = points(b)
        return zip(p, q).reduce(0.0) { $0 + abs(Double($1.0) - Double($1.1)) } / 255 / Double(p.count)
    }
    /// How many points of the page, as the phone is held now, differ above a height.
    func changed(_ a: UIImage, _ b: UIImage, above end: CGFloat) -> Int {
        let size = app.frame.size, w = Int(size.width), h = Int(size.height)
        func points(_ image: UIImage) -> [UInt8] {
            let form = UIGraphicsImageRendererFormat()
            form.scale = 1
            let turned = UIGraphicsImageRenderer(size: size, format: form).image { _ in image.draw(in: CGRect(origin: .zero, size: size)) }
            var data = [UInt8](repeating: 0, count: w * h * 4)
            data.withUnsafeMutableBytes { room in
                let c = CGContext(data: room.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
                if let picture = turned.cgImage { c?.draw(picture, in: CGRect(x: 0, y: 0, width: w, height: h)) }
            }
            return Array(data[..<(w * 4 * min(h, max(0, Int(end))))])
        }
        let p = points(a), q = points(b)
        var count = 0
        for n in stride(from: 0, to: min(p.count, q.count), by: 4) where max(abs(Int(p[n]) - Int(q[n])), abs(Int(p[n + 1]) - Int(q[n + 1])), abs(Int(p[n + 2]) - Int(q[n + 2]))) > 40 { count += 1 }
        return count
    }
    func same(_ a: UIImage, _ b: UIImage, _ s: String) { let d = apart(a, b); say(d < 0.02, "\(s) (\(String(format: "%.4f", d)) apart)") }
    func other(_ a: UIImage, _ b: UIImage, _ s: String) { let d = apart(a, b); say(d > 0.03, "\(s) (\(String(format: "%.4f", d)) apart)") }
    /// A finger from the screen's left edge to a part of its width.
    func swipe(to part: CGFloat, _ speed: XCUIGestureVelocity = .default, hold: TimeInterval = 0) {
        app.coordinate(withNormalizedOffset: CGVector(dx: 0, dy: 0.5)).press(forDuration: 0.05, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: part, dy: 0.5)), withVelocity: speed, thenHoldForDuration: hold)
        pause(1.4)
    }
    /// What UIKit itself shows: menus and alerts.
    @discardableResult func native(_ name: String) -> [String] {
        shot(name)
        let alerts = app.alerts.allElementsBoundByIndex.map { a in "alert \"\(a.label)\" \(a.staticTexts.allElementsBoundByIndex.map(\.label)) buttons \(a.buttons.allElementsBoundByIndex.map(\.label))" }
        let all = app.buttons.allElementsBoundByIndex, labels = all.map(\.label)
        let buttons = all.map { "\"\($0.label)\"\($0.isEnabled ? "" : " off")\($0.isSelected ? " on" : "") \(Int($0.frame.minX)),\(Int($0.frame.minY)) \(Int($0.frame.width))x\(Int($0.frame.height))" }
        note("\(name): alerts \(alerts) buttons \(buttons)")
        return labels
    }
    @discardableResult func choose(_ label: String, wait: TimeInterval = 1.4) -> Bool {
        let b = app.buttons[label].firstMatch
        guard b.waitForExistence(timeout: 2) else { say(false, "an entry \"\(label)\""); return false }
        b.tap(); pause(wait); return true
    }
    /// A tap on the page beside a menu or a list, which closes it.
    func beside() { screen(24, high * 0.62).tap(); pause(1.4) }
    /// The keyboard's place while it's on the screen. Its first showing explains itself.
    @discardableResult func keyboard(_ when: String) -> CGRect? {
        let tip = app.buttons["Continue"].firstMatch
        if tip.exists { note("the keyboard's tip"); tip.tap(); pause(1) }
        let k = app.keyboards.firstMatch
        guard k.exists, k.frame.height > 80 else { note("\(when): no keyboard"); return nil }
        note("\(when): keyboard at \(k.frame)"); return k.frame
    }
    /// With the keyboard on the screen, or as one that is plugged in.
    func type(_ text: String) {
        keyboard("typing \"\(text.prefix(12))\"")
        for letter in text {
            let name = letter == " " ? "space" : letter == "\n" ? "return" : String(letter)
            let key = letter == "\n" ? app.buttons["return"].firstMatch : app.keys[name].firstMatch
            if key.exists && key.isHittable { key.tap() } else { app.typeKey(String(letter), modifierFlags: []) }
        }
        pause(0.6)
    }
    func start(_ look: String, _ theme: String, dark: Bool = false, also: [String: String] = [:]) {
        app.terminate()
        ask("appearance", dark ? "dark" : "light")
        XCUIDevice.shared.orientation = .portrait
        let files = FileManager.default, data = env["DATA"]! + "/Library/Application Support/Flectar"
        try? files.removeItem(atPath: data)
        do {
            try files.createDirectory(atPath: data, withIntermediateDirectories: true)
            try files.copyItem(atPath: env["SEEDS"]! + "/\(theme).db", toPath: data + "/flectar-mail.db")
        } catch { note("NO seed \(error)") }
        app.launchEnvironment = ["FLECTAR_LOOK": look, "FLECTAR_STARTUP_METRICS": "1"].merging(also) { $1 }
        let begun = Date()
        app.launch()
        note("== \(look), theme \(theme), phone \(dark ? "dark" : "light"): started in \(String(format: "%.1f", Date().timeIntervalSince(begun))) s, window \(app.frame)")
        wide = app.frame.width; high = app.frame.height
        pause(5)
        let system = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        for word in ["Don’t Allow", "Don't Allow", "Not Now"] where system.buttons[word].exists { note("the system asked, \(word)"); system.buttons[word].tap(); pause(1) }
    }
    /// Turns the phone with a new message open and writes into it. Above the keyboard there is room for
    /// one row, the text and Send.
    func sideways(_ i: String) {
        XCUIDevice.shared.orientation = .landscapeLeft
        pause(1); shot(i + "0-turned-1s"); pause(2); keyboard(i + "0-turned"); let turned = see(i + "0-turned-3s")
        let size = app.frame.size
        note("\(i): the app is \(size)")
        let keys = keyboard(i + "1-to")
        say(keys != nil, "\(i): the keyboard is there sideways too")
        let end = keys?.minY ?? size.height
        type("to"); let to = see(i + "1-to-typed")
        say(changed(turned, to, above: end) > 60, "\(i): what is typed into To shows")
        // The text is between the one row and Send.
        screen(size.width / 2, 120).tap(); pause(1.6)
        let text = see(i + "2-text"); type("sideways")
        say(changed(text, see(i + "3-text-typed"), above: end) > 120, "\(i): and so does the text")
        // Subject is right above it now.
        screen(size.width / 2, 40).tap(); pause(1.6)
        let row = see(i + "4-row"); type("topic")
        say(changed(row, see(i + "5-row-typed"), above: end) > 60, "\(i): and the subject")
        screen(size.width / 2, 45).press(forDuration: 0.05, thenDragTo: screen(size.width / 2, 190)); pause(1.4); shot(i + "6-rows-scrolled")
        XCUIDevice.shared.orientation = .portrait; pause(3); keyboard(i + "7-upright"); shot(i + "7-upright")
    }
    /// A setting of the phone's own, which real.sh changes as it finds the file.
    func ask(_ setting: String, _ value: String) {
        let files = FileManager.default, done = out + "/done"
        try? files.removeItem(atPath: done)
        files.createFile(atPath: out + "/ask-\(setting)-\(value)", contents: nil)
        for _ in 0..<60 where !files.fileExists(atPath: done) { pause(0.25) }
        if !files.fileExists(atPath: done) { say(false, "\(setting) is \(value)") }
    }
    func contrast(_ on: Bool) { ask("increase_contrast", on ? "enabled" : "disabled"); pause(2.5) }
    func phone(dark: Bool) { ask("appearance", dark ? "dark" : "light"); pause(3) }
    /// An iPad's keyboard has a key that puts it away. A tap into the text it was for brings it back.
    func keyboardAgain() {
        let away = app.buttons["Hide keyboard"].firstMatch
        guard away.waitForExistence(timeout: 2) else {
            say(false, "the key that hides the keyboard, among \(app.keyboards.buttons.allElementsBoundByIndex.map(\.label))"); return
        }
        away.tap(); pause(1.6)
        say(keyboard("after its own key") == nil, "its own key puts the iPad's keyboard away"); shot("p10-keyboard-away")
        tap(wide / 2, high * 0.5, wait: 1.6)
        say(keyboard("after a tap into the text") != nil, "a tap into the text brings the keyboard back"); shot("p11-keyboard-again")
    }
    override func setUp() { continueAfterFailure = true }
}

final class RealTests: RealCase {
    /// The menus, a held message and the way back from one.
    func test1AppleMenus() {
        start("apple", "system"); shot("a01-mail")
        tap(316, 85); native("a02-filter")
        if !choose("Unread") { beside() }
        shot("a03-filtered")
        tap(316, 85); native("a04-filter-again"); beside(); native("a05-closed-beside")
        tap(316, 85); if !choose("All Mail") { beside() }
        tap(200, 160, wait: 2.5); shot("a06-reader")
        tap(-30, 85); native("a07-more"); beside()
        hold(150, 209); native("a08-held"); beside(); shot("a09-after-held")
        tap(33, 85, wait: 1.6); shot("a10-back")
        screen(200, 300).press(forDuration: 0.1, thenDragTo: screen(200, 80)); pause(1.2); shot("a11-scrolled")
    }
    /// Writing a message: the keyboard, the lists of its sender and signature, and the question about a draft.
    func test2AppleComposer() {
        start("apple", "system")
        tap(-43, -49, wait: 2); shot("b01-composer")
        tap(200, 320); type("hello"); shot("b02-keyboard")
        type("\n\n\n\n\n\n\n\n\n\n\nlast line"); shot("b03-long-text")
        tap(58, 269); let sizes = native("b04-sizes"); say(sizes.contains("Normal"), "the list of sizes over the keyboard"); beside()
        keyboard("after the list of sizes")
        tap(206, 137); let senders = native("b05-from")
        say(keyboard("under the list of senders") != nil, "the keyboard stays under the list of senders")
        say(senders.contains { $0.contains("other@flectar.test") }, "UIKit's list of senders")
        if let other = senders.first(where: { $0.contains("other@flectar.test") }) { choose(other) } else { beside() }
        shot("b06-from-chosen")
        tap(-33, 137); let words = native("b07-signature")
        say(keyboard("under the list of signatures") != nil, "and under the list of signatures")
        say(words.contains("Short"), "UIKit's list of signatures")
        if words.contains("Short") { choose("Short") } else { beside() }
        shot("b08-signature-chosen")
        tap(200, 320); type("x"); keyboard("before the question")
        tap(-26, 85); native("b09-question"); keyboard("under the question")
        if app.alerts.buttons["Keep"].exists {
            app.alerts.buttons["Keep"].tap(); pause(1.4); shot("b10-after-keep")
            say(keyboard("after Keep") != nil, "the keyboard is back after the question")
            type("again"); shot("b11-typed-again")
            tap(-26, 85); native("b12-asked-again")
        } else { say(false, "the question about the draft") }
        if app.alerts.buttons["Discard"].exists { app.alerts.buttons["Discard"].tap(); pause(1.5) } else { say(false, "Discard") }
        native("b13-after-discard")
        tap(200, 160, wait: 2.5); shot("b14-reader")
    }
    /// Settings' pages and a list of theirs, a contact, a form with its buttons, and the phone on its side.
    func test3ApplePages() {
        start("apple", "system")
        tap(33, 85); shot("c01-sidebar")
        tap(90, -62, wait: 2); shot("c02-settings")
        tap(196, 676); let titles = native("c03-list")
        if titles.count > 2 { choose(titles[2]) }
        shot("c04-chosen")
        tap(197, 800, wait: 2); shot("c05-dark")
        tap(196, 676); native("c06-list-dark"); beside()
        tap(85, 800, wait: 2); shot("c06b-light-again")
        tap(-38, 85, wait: 1.6); shot("c07-closed")
        tap(270, -50, wait: 1.6); shot("c07a-contacts")
        tap(200, 150, wait: 1.8); shot("c07b-contact")
        tap(30, 85, wait: 1.6); shot("c07c-contacts-again")
        tap(127, -50, wait: 1.6); shot("c08-calendar")
        tap(-43, -49, wait: 2); shot("c09-event")
        tap(196, 170); type("party"); keyboard("in the event"); shot("c10-event-keyboard")
        tap(200, 300, wait: 0.5)
        XCUIDevice.shared.orientation = .landscapeLeft; pause(2); shot("c11-turned"); XCUIDevice.shared.orientation = .portrait; pause(1.5)
    }
    /// A dark app on a light phone and the other way round, in both looks, and the keyboard in the app's own look.
    func test4Styles() {
        for (look, theme, dark) in [("apple", "dark", false), ("apple", "light", true), ("flectar", "dark", false), ("flectar", "light", true)] {
            start(look, theme, dark: dark)
            let name = "d-\(look)-\(theme)-on-\(dark ? "dark" : "light")"
            shot(name)
            tap(170, 85, wait: 2); keyboard(name); shot(name + "-keyboard")
        }
        start("flectar", "light")
        tap(-42, -156, wait: 2); shot("e01-composer")
        tap(200, 340); type("hello"); shot("e02-keyboard")
        // With the app's theme on "System" it follows the phone, as it starts and while it is open.
        for look in ["apple", "flectar"] {
            start(look, "system", dark: true); let dark = see("s-\(look)-1-started-dark")
            phone(dark: false)
            other(dark, see("s-\(look)-2-now-light"), "\(look): the app turns light with the phone")
            phone(dark: true)
            same(dark, see("s-\(look)-3-dark-again"), "\(look): and dark again")
        }
        phone(dark: false)
    }
    /// A finger from the screen's edge goes a page back, as in the system's own apps.
    func test5Swipes() {
        for look in ["apple", "flectar"] {
            start(look, "system")
            let g = "g-\(look)-", list = see(g + "0-list")
            tap(200, 160, wait: 2.5); let message = see(g + "1-message")
            other(list, message, "\(look): a message opens")
            swipe(to: 0.3, .slow, hold: 0.5); same(message, see(g + "2-rested"), "\(look): a short one that rests lets the page be")
            swipe(to: 0.3, .fast); same(list, see(g + "3-flicked"), "\(look): a flick goes back")
            tap(200, 160, wait: 2.5); other(list, see(g + "4-message"), "\(look): the message opens again")
            swipe(to: 0.8); same(list, see(g + "5-back"), "\(look): a long one goes back")
            swipe(to: 0.8); let folders = see(g + "6-folders")
            other(list, folders, "\(look): from the list it brings in the folders")
            swipe(to: 0.8); same(folders, see(g + "7-folders-stay"), "\(look): which stay")
            tap(-10, 400, wait: 1.6); same(list, see(g + "8-list"), "\(look): a tap beside them puts them away")
            // One that goes up instead scrolls the list, also from the edge.
            for x in [2, 14, 40] as [CGFloat] {
                screen(x, 560).press(forDuration: 0.05, thenDragTo: screen(x, 260)); pause(1.4)
                other(list, see(g + "9-scrolled-\(Int(x))"), "\(look): the list scrolls under a finger \(Int(x)) from the edge")
                screen(200, 260).press(forDuration: 0.05, thenDragTo: screen(200, 700)); pause(1.8)
            }
            // What lies over a page isn't one to go back from.
            if look == "apple" { tap(-43, -49, wait: 2) } else { tap(-42, -156, wait: 2) }
            tap(200, 340); type("kept"); let written = see(g + "10-composer")
            swipe(to: 0.8); same(written, see(g + "11-composer-stays"), "\(look): a message being written stays")
        }
        start("apple", "system")
        tap(33, 85); tap(90, -62, wait: 2); let settings = see("g-settings-0")
        swipe(to: 0.8); let sections = see("g-settings-1-sections")
        other(settings, sections, "Settings' sections come in")
        start("apple", "system")
        tap(270, -50, wait: 1.6); let people = see("g-contacts-0")
        tap(200, 150, wait: 1.8); other(people, see("g-contacts-1-contact"), "a contact opens")
        swipe(to: 0.8); same(people, see("g-contacts-2-back"), "and the swipe goes back to the list")
        // A row's own swipe starts away from the edge.
        tap(55, -50, wait: 1.6); let rows = see("g-row-0")
        screen(330, 330).press(forDuration: 0.05, thenDragTo: screen(150, 330), withVelocity: .slow, thenHoldForDuration: 0.4); pause(1.2)
        other(rows, see("g-row-1-swiped"), "a row's swipe archives")
        // UIKit's own menu over a message closes before anything else happens.
        tap(55, -50, wait: 1.6); tap(200, 160, wait: 2.5); let open = see("g-menu-0")
        tap(-30, 85); native("g-menu-1"); swipe(to: 0.8); same(open, see("g-menu-2"), "a menu closes, and the message stays")
        swipe(to: 0.8); other(open, see("g-menu-3"), "and the next swipe goes back")
        // The same with a flick, which is over before the menu has closed.
        tap(200, 160, wait: 2.5); let again = see("g-menu-4")
        tap(-30, 85); native("g-menu-5"); swipe(to: 0.3, .fast); same(again, see("g-menu-6"), "a flick closes a menu too, and the message stays")
        swipe(to: 0.3, .fast); other(again, see("g-menu-7"), "and the next flick goes back")
    }
    /// A finger that starts at the very side of the screen: an event's form scrolls, and a row's own swipe works
    /// where the page's doesn't begin.
    func test6Sides() {
        for look in ["apple", "flectar"] {
            start(look, "system")
            let v = "v-\(look)-", rows = see(v + "0-list"), end: CGFloat = 540
            // To the right, away from the edge: the row marks its message once, and no folders come in.
            screen(40, 330).press(forDuration: 0.05, thenDragTo: screen(230, 330), withVelocity: .slow, thenHoldForDuration: 0.4); pause(1.6)
            let marked = see(v + "1-marked"), few = changed(rows, marked, above: end)
            say(few > 30 && few < 9000, "\(look): a swipe from 40 to the right marks the row, with no folders (\(few) points)")
            screen(40, 330).press(forDuration: 0.05, thenDragTo: screen(230, 330), withVelocity: .slow, thenHoldForDuration: 0.4); pause(1.6)
            say(changed(rows, see(v + "2-marked-back"), above: end) < few / 2, "\(look): and the same swipe takes it back")
            // To the left, from the last points of the screen.
            screen(wide - 2, 330).press(forDuration: 0.05, thenDragTo: screen(wide - 210, 330), withVelocity: .slow, thenHoldForDuration: 0.4); pause(1.6)
            other(rows, see(v + "3-archived"), "\(look): a swipe from the right edge archives")
            tap(look == "apple" ? 127 : 150, look == "apple" ? -50 : -75, wait: 1.8); shot(v + "4-calendar")
            if look == "apple" { tap(-43, -49, wait: 2) } else { tap(-42, -156, wait: 2) }
            for x in [2, wide - 2] {
                // Above the keyboard, which comes with the title.
                let form = see(v + "5-form-\(Int(x))")
                screen(x, 400).press(forDuration: 0.05, thenDragTo: screen(x, 170)); pause(1.4)
                let points = changed(form, see(v + "6-form-scrolled-\(Int(x))"), above: 460)
                say(points > 3000, "\(look): an event's form scrolls under a finger at \(Int(x)) (\(points) points)")
                screen(200, 180).press(forDuration: 0.05, thenDragTo: screen(200, 440)); pause(1.8)
            }
        }
    }
    func test7Sideways() {
        for look in ["apple", "flectar"] {
            start(look, "system")
            if look == "apple" { tap(-43, -49, wait: 2) } else { tap(-42, -156, wait: 2) }
            sideways("i-\(look)-")
        }
    }
    /// A keyboard that closed while the phone was on its side leaves no room behind once it is upright again.
    func test8Turned() {
        start("apple", "system")
        tap(-43, -49, wait: 2); let upright = see("j-1-composer")
        tap(-26, 85, wait: 1.6)
        XCUIDevice.shared.orientation = .landscapeLeft; pause(2.5)
        screen(app.frame.width / 2, 26).tap(); pause(1.6)
        say(keyboard("j: in the search field") != nil, "the keyboard is there for the search"); shot("j-2-search")
        screen(app.frame.width / 2, 100).tap(); pause(2); shot("j-3-message")
        say(keyboard("j: with a message open") == nil, "it goes when a message opens")
        XCUIDevice.shared.orientation = .portrait; pause(2.5); shot("j-4-upright")
        tap(33, 85, wait: 1.6); tap(-43, -49, wait: 2)
        same(upright, see("j-5-composer-again"), "a new message has the whole screen again")
    }
    /// The row with the cursor shows on a phone's side with nothing typed: Cc after a tap into it, and To in a
    /// message that was opened there.
    func test9Rows() {
        start("apple", "system")
        tap(-43, -49, wait: 2); tap(325, 185); tap(200, 226, wait: 1.6); shot("l-1-cc")
        XCUIDevice.shared.orientation = .landscapeLeft; pause(3)
        var end = keyboard("l: the cursor in Cc, turned")?.minY ?? app.frame.height, row = see("l-2-cc-turned")
        type("cc"); say(changed(row, see("l-3-cc-typed"), above: end) > 60, "what is typed into Cc shows on the side")
        XCUIDevice.shared.orientation = .portrait; pause(3); shot("l-4-cc-upright")
        start("apple", "system")
        XCUIDevice.shared.orientation = .landscapeLeft; pause(3); shot("l-5-list-on-its-side")
        screen(app.frame.width - 103, app.frame.height - 44).tap(); pause(2.5)
        end = keyboard("l: a new message on the side")?.minY ?? app.frame.height; row = see("l-6-new-on-its-side")
        type("to"); say(changed(row, see("l-7-to-typed"), above: end) > 60, "what is typed into To shows in a message opened on the side")
        XCUIDevice.shared.orientation = .portrait; pause(3); shot("l-8-to-upright")
    }
}

/// The app's colors with Increase Contrast, chosen while it is open.
final class ContrastTests: RealCase {
    func test1Contrast() {
        start("apple", "system"); let before = see("k-1-list")
        contrast(true); let after = see("k-2-list-high")
        note("the list changed by \(String(format: "%.4f", apart(before, after)))")
        tap(33, 85); tap(90, -62, wait: 2); shot("k-3-settings-high")
        tap(-38, 85, wait: 1.6); tap(-43, -49, wait: 2)
        tap(200, 185); type("someone,"); tap(200, 420); type("hello"); shot("k-4-composer-high")
        phone(dark: true); shot("k-5-composer-high-dark")
        tap(-26, 85); native("k-6-question-high-dark")
        if app.alerts.buttons["Discard"].exists { app.alerts.buttons["Discard"].tap(); pause(1.5) }
        shot("k-7-list-high-dark")
        tap(33, 85); tap(90, -62, wait: 2); shot("k-8-settings-high-dark")
        tap(-38, 85, wait: 1.6); tap(127, -50, wait: 1.6); shot("k-9-calendar-high-dark")
        contrast(false); shot("k-10-calendar-dark")
        phone(dark: false)
    }
}

/// From one field to the next in a message, for the film of the keyboard.
final class FieldTests: RealCase {
    func test1Fields() {
        start("apple", "system")
        tap(-43, -49, wait: 2.5); keyboard("a new message"); pause(1)
        for (name, y) in [("subject", CGFloat(227)), ("text", 400), ("to", 185), ("text", 400), ("subject", 227)] {
            note("film: a tap into \(name) at \(String(format: "%.2f", Date().timeIntervalSince1970))"); tap(230, y, wait: 1.5)
        }
        shot("h01-fields")
        say(keyboard("after the fields") != nil, "the keyboard is there after five fields")
        // Without a field it goes, and Send comes down to the screen's end.
        tap(-26, 85, wait: 1.5); native("h02-closed")
    }
}

/// The same on an iPad, where the pages stand side by side.
final class PadTests: RealCase {
    func test1Pages() {
        start("apple", "system"); shot("p01-mail")
        tap(430, 210, wait: 2.5); shot("p02-message")
        for (n, x) in [("p03-calendar", CGFloat(64)), ("p04-files", 98), ("p05-contacts", 132), ("p06-settings", 166)] { tap(x, 101, wait: 2); shot(n) }
        tap(30, 101, wait: 2); shot("p07-mail")
        tap(595, 101, wait: 2.5); shot("p08-composer")
        tap(wide / 2, high * 0.5); type("hello"); shot("p09-keyboard")
        keyboardAgain()
    }
    /// Turned with a message open, which stays.
    func test2Turned() {
        start("apple", "system")
        tap(430, 210, wait: 2.5); let upright = see("p12-message")
        XCUIDevice.shared.orientation = .landscapeLeft; pause(3); shot("p13-turned"); note("the app is \(app.frame.size)")
        XCUIDevice.shared.orientation = .portrait; pause(3)
        same(upright, see("p14-upright"), "the message is there once the iPad is upright again")
    }
}

/// Main's app at the same places, for pictures of how it was. Its controls stand a little apart from mine.
final class WasTests: RealCase {
    func test1Pages() {
        start("apple", "system"); shot("a01-mail")
        tap(331, 85); shot("a02-filter"); beside()
        tap(200, 160, wait: 2.5); shot("a06-reader")
        tap(362, 85); shot("a07-more"); beside()
        tap(30, 85, wait: 1.6); shot("a10-back")
        screen(200, 300).press(forDuration: 0.1, thenDragTo: screen(200, 80)); pause(1.2); shot("a11-scrolled")
    }
    func test2Composer() {
        start("apple", "system")
        tap(349, 773, wait: 2); shot("b01-composer")
        tap(200, 318); type("hello"); shot("b02-keyboard")
        tap(200, 137); shot("b05-from"); beside()
        tap(366, 85); shot("b09-question")
    }
    func test3Pages() {
        start("apple", "system")
        tap(30, 85); shot("c01-sidebar")
        tap(90, 788, wait: 2); shot("c02-settings")
        tap(196, 679); shot("c03-list"); beside()
        start("apple", "dark"); shot("c05-list-dark")
        tap(30, 85); tap(90, 788, wait: 2); shot("c05-dark"); tap(196, 679); shot("c06-list-dark")
        start("apple", "system")
        tap(271, 773, wait: 1.6); shot("c07a-contacts")
        tap(200, 150, wait: 1.8); shot("c07b-contact")
        tap(30, 85, wait: 1.6); shot("c07c-contacts-again")
        tap(128, 773, wait: 1.6); shot("c08-calendar")
        tap(349, 773, wait: 2); shot("c09-event")
        tap(196, 170); type("party"); shot("c10-event-keyboard")
    }
    func test5Sideways() {
        start("apple", "system")
        tap(349, 773, wait: 2); sideways("i-apple-")
    }
}

final class WasFieldTests: RealCase {
    func test1Fields() {
        start("apple", "system")
        tap(349, 773, wait: 2.5); keyboard("a new message"); pause(1)
        for (name, y) in [("subject", CGFloat(226)), ("text", 400), ("to", 185), ("text", 400), ("subject", 226)] {
            note("film: a tap into \(name) at \(String(format: "%.2f", Date().timeIntervalSince1970))"); tap(230, y, wait: 1.5)
        }
        shot("h01-fields"); keyboard("after the fields")
    }
}

final class WasPadTests: RealCase {
    func test1Pages() {
        start("apple", "system"); shot("p01-mail")
        tap(430, 210, wait: 2.5); shot("p02-message")
        for (n, x) in [("p03-calendar", CGFloat(64)), ("p04-files", 95), ("p05-contacts", 125), ("p06-settings", 155)] { tap(x, 101, wait: 2); shot(n) }
        tap(35, 101, wait: 2); shot("p07-mail")
        tap(602, 101, wait: 2.5); shot("p08-composer")
        tap(wide / 2, high * 0.5); type("hello"); shot("p09-keyboard")
        keyboardAgain()
    }
}

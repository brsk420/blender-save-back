// swift set_default.swift /path/to/BlenderOpener.app fbx obj glb ...
// Makes the app the default "Open" handler for the given extensions.
import AppKit
import UniformTypeIdentifiers

let args = CommandLine.arguments
let appURL = URL(fileURLWithPath: args[1])
let exts = Array(args.dropFirst(2))
let group = DispatchGroup()
var failed = false
for ext in exts {
    guard let t = UTType(filenameExtension: ext) else {
        print("\(ext): no UTType"); failed = true; continue
    }
    group.enter()
    NSWorkspace.shared.setDefaultApplication(at: appURL, toOpen: t) { err in
        if let err = err { print("\(ext) (\(t.identifier)): FAILED \(err.localizedDescription)"); failed = true }
        else { print("\(ext) (\(t.identifier)): ok") }
        group.leave()
    }
}
group.wait()
for ext in exts {
    if let t = UTType(filenameExtension: ext), let u = NSWorkspace.shared.urlForApplication(toOpen: t) {
        print("  .\(ext) -> \(u.path)")
    }
}
exit(failed ? 1 : 0)

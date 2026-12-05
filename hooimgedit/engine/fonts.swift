// Enumerate installed host faces only. No input paths or font files leave the host.
import Foundation
import CoreText
let paths = ["/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/Supplemental/Songti.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]
var rows: [[String:Any]] = []
for path in paths {
 if let descriptors = CTFontManagerCreateFontDescriptorsFromURL(URL(fileURLWithPath:path) as CFURL) as? [CTFontDescriptor] {
  for (index,descriptor) in descriptors.enumerated() {
   if let face = CTFontDescriptorCopyAttribute(descriptor,kCTFontNameAttribute) as? String { rows.append(["path":path,"index":index,"face":face]) }
  }
 }
}
let data = try JSONSerialization.data(withJSONObject: rows)
print(String(data:data,encoding:.utf8)!)

import Foundation
import Vision
import AppKit
let url=URL(fileURLWithPath:CommandLine.arguments[1])
let image=NSImage(contentsOf:url)!
var rect=NSRect(origin:.zero,size:image.size)
let cg=image.cgImage(forProposedRect:&rect,context:nil,hints:nil)!
let request=VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.recognitionLanguages=["zh-Hans","en-US"]
request.usesLanguageCorrection=true
try VNImageRequestHandler(cgImage:cg).perform([request])
let results=(request.results ?? []).compactMap { item -> [String:Any]? in
 guard let c=item.topCandidates(1).first else{return nil}
 let b=item.boundingBox
 return ["text":c.string,"x":Int(floor(b.minX*Double(cg.width))),"y":Int(floor((1-b.maxY)*Double(cg.height))),"w":Int(ceil(b.width*Double(cg.width))),"h":Int(ceil(b.height*Double(cg.height))),"origin":"host-vision-auto","ocrConfidence":Double(c.confidence)*100]
}
let data=try JSONSerialization.data(withJSONObject:results,options:[.prettyPrinted,.sortedKeys])
FileHandle.standardOutput.write(data)

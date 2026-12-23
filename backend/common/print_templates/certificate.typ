#let d = json(bytes(sys.inputs.at("data")))
#set page(paper: "a4", flipped: true, margin: 9mm)
#set text(fill: rgb("#182943"), size: 12pt)
#set align(center + horizon)
#block(width: 100%, height: 100%, stroke: 2pt + rgb("#182943"), inset: 5mm)[
  #block(width: 100%, height: 100%, stroke: 0.75pt + rgb("#4665b0"), inset: 10mm)[
    #text(size: 17pt, fill: rgb("#294daa"), weight: "bold")[T-Career]
    #v(4mm)
    #text(size: 23pt)[Certificate of Completion]
    #v(7mm)
    This certifies that
    #v(3mm)
    #text(size: 26pt, weight: "bold", d.student)
    #v(4mm)
    has successfully completed the course
    #v(3mm)
    #text(size: 19pt, fill: rgb("#294daa"), weight: "bold", d.course)
    #v(5mm)
    Issued on #d.issued
    #v(10mm)
    #grid(columns: (1fr, 1fr, 1fr), align: center + horizon,
      [Certificate ID #linebreak() #strong(d.number)],
      [#strong[T-Career Platform] #linebreak() AI-Powered Learning],
      [#image(bytes(d.qr), format: "png", width: 25mm, alt: "Verification QR")
       #linebreak() Scan to verify],
    )
  ]
]

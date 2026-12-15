"""Tiny synthetic clips; no screen, camera, microphone or external download."""
import io
import av
from PIL import Image


def clip(ext):
    buf=io.BytesIO()
    with av.open(buf,"w",format=ext) as dst:
        stream=dst.add_stream("libx264" if ext=="mp4" else "libvpx",rate=8)
        stream.width=96;stream.height=64;stream.pix_fmt="yuv420p"
        for i in range(24):
            frame=av.VideoFrame.from_image(Image.new("RGB",(96,64),(i*9,48,160)))
            for packet in stream.encode(frame):dst.mux(packet)
        for packet in stream.encode(None):dst.mux(packet)
    return buf.getvalue()

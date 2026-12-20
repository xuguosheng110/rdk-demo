#!/usr/bin/python3
"""Extract the SZSYHTLt intrinsic and stereo matrices without writing to EEPROM."""
import argparse
import struct
import subprocess
import cv2
import numpy as np

def read_stereo(bus):
    def page(offset):
        args = ["i2ctransfer", "-y", str(bus), "w2@0x50", "0", str(offset), "r64"]
        return bytes(int(v,16) for v in subprocess.check_output(args,text=True).split())
    raw = b"".join(page(i) for i in (0,64,128))
    if raw[:10] != b"SZSYHTLt\x01\x00" or raw[13] != 8 or sum(raw[:15]) % 255 + 1 != raw[15]:
        raise ValueError("Unsupported format or header checksum")
    def eye(i):
        w,h,fx,fy,cx,cy,*d = struct.unpack_from('<ii12f',raw,i)
        k = np.array([[fx,0.,cx],[0.,fy,cy],[0.,0.,1.]])
        if not (400<fx<600 and 400<fy<600 and abs(cx-544)<45 and abs(cy-640)<45):
            raise ValueError("Intrinsics do not fit the 1088x1280 stream")
        return k,np.array([d])
    rt = np.array(struct.unpack_from('<12f',raw,140))
    R,T = rt[:9].reshape(3,3),rt[9:].reshape(3,1)
    if not np.allclose(R.T@R,np.eye(3),atol=.0001) or not -.12<T[0,0]<-.01:
        raise ValueError("Invalid stereo extrinsics")
    print("EEPROM metadata",struct.unpack_from("<ii",raw,16),"angle",raw[12]*90,
          "baseline field (mm)",round(np.linalg.norm(T)*1000,2))
    return [eye(16),eye(72)],R,T

def write_calib(path,cameras,R,T):
    out=cv2.FileStorage(path,cv2.FILE_STORAGE_WRITE)
    if not out.isOpened():
        raise OSError(path)
    out.write("image_width",1088)
    out.write("image_height",1280)
    for name,(k,d) in zip(["left","right"],cameras):
        out.write(name+"_camera_matrix",k)
        out.write(name+"_distortion_coefficients",d)
    out.write("R",R)
    out.write("T",T)
    out.release()

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument('output')
    p.add_argument('--bus',type=int,default=6)
    a=p.parse_args()
    write_calib(a.output,*read_stereo(a.bus))

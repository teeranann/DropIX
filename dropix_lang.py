# -*- coding: utf-8 -*-
"""
dropix_lang.py — the language of the DropIX window: English (the texts in the code) or Thai.

Every text that a widget or a message box gets passes tk.Misc._options; install() puts tr() there and remembers the
English text of each widget, so set_lang() changes all open windows at once, without a restart and without touching
the work in progress. A text that is not in TH or PATTERNS stays English. Results in tables and files (CSV, copy) and
the names of the fits stay English on purpose: files from both languages can be put together.

Adding a text: TH["the English text, without the icon before it"] = "ข้อความไทย". A "|" marks where a long Thai line
may break (Thai has no spaces between words, and Tk does not know the words); _wrap() uses the marks.

Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropIX).
"""
from __future__ import annotations
import re
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import dropix_theme as th

LANG = ["EN"]

TH = {
    'Method': 'วิธีวัด',
    'Contact angle': 'มุมสัมผัส',
    'Surface tension': 'แรงตึงผิว',
    'Sliding angle': 'มุมไถล',
    'Sessile drop: θ on a surface': 'หยดวางบนผิว: θ',
    'Pendant drop: γ of a liquid': 'หยดแขวน: γ ของของเหลว',
    'Tilting stage: angle the drop slides': 'แท่นเอียง: มุมที่หยดไถล',
    'drop shape analysis': 'วิเคราะห์รูปทรงหยด',
    'About': 'เกี่ยวกับ',
    'Back': 'กลับ',
    'Open the video': 'เปิดวิดีโอ',
    'Open video …': 'เปิดวิดีโอ …',
    'Image adjustments': 'ปรับภาพ',
    'Pick the frame': 'เลือกเฟรม',
    'Slider under the video.': 'ใช้แถบเลื่อนใต้วิดีโอ',
    'previous': 'ก่อนหน้า',
    'next': 'ถัดไป',
    '‹ previous': '‹ ก่อนหน้า',
    'next ›': 'ถัดไป ›',
    'This frame ✓': 'ใช้เฟรมนี้ ✓',
    'Save the results': 'บันทึกผล',
    'copy, picture, CSV': 'คัดลอก, รูปภาพ, CSV',
    'Copy result': 'คัดลอกผล',
    'Picture (PNG) …': 'รูปภาพ (PNG) …',
    'Append to CSV …': 'เพิ่มลงไฟล์ CSV …',
    'Session (CSV) …': 'ผลทั้งหมดรอบนี้ (CSV) …',
    'Brightness': 'ความสว่าง',
    'Contrast': 'คอนทราสต์',
    'Solid Black (Off)': 'ดำทึบ (ปิด)',
    'Solid Black (ON)': 'ดำทึบ (เปิด)',
    'Differential (Off)': 'ภาพผลต่าง (ปิด)',
    'Differential (ON)': 'ภาพผลต่าง (เปิด)',
    'Diff frames': 'ผลต่างกี่เฟรม',
    'Set in the Contact angle steps; they apply to every method.':
        'ตั้งค่า|ได้|ใน|ขั้นตอน|ของ|มุม|สัมผัส ใช้กับ|ทุก|วิธี',
    'a drop sitting on the sample': 'หยดวางบนตัวอย่าง',
    'the frame to measure': 'เฟรมที่จะวัด',
    'Measure the angle': 'วัดมุม',
    'Auto: baseline, edge, angle': 'อัตโนมัติ: เส้นฐาน ขอบ มุม',
    'Auto': 'อัตโนมัติ',
    'Crop first': 'ครอปก่อน',
    'Drag a box on the video, then:': 'ลากกรอบบนวิดีโอ แล้วกด:',
    'Crop': 'ครอป',
    'By hand': 'ทำเองทีละขั้น',
    '1  Baseline: click B1, B2': '1  เส้นฐาน: คลิก B1, B2',
    '2  Apply the baseline': '2  ใช้เส้นฐานนี้',
    '3  Select the drop': '3  เลือกหยด',
    '4  Find the edge': '4  หาขอบหยด',
    '5  Fit the edge': '5  ฟิตขอบ',
    '6  Calculate the angle': '6  คำนวณมุม',
    'Fit': 'วิธีฟิต',
    'edit points': 'แก้จุด',
    'Every frame · compare fits': 'ทุกเฟรม · เทียบวิธีฟิต',
    'θ over time': 'θ ตามเวลา',
    'θ over time runs by itself after a measurement. Every frame: more settings. Compare fits: every fit on the frame shown, with the one recommended.':
        'θ ตามเวลา|จะ|คำนวณ|ให้|เอง|หลัง|วัด ปุ่ม "ทุก|เฟรม" มี|ตัวเลือก|เพิ่ม ส่วน "เทียบ|วิธี|ฟิต" ลอง|ทุก|วิธี|กับ|เฟรม|ที่|แสดง|อยู่ พร้อม|บอก|วิธี|ที่|แนะนำ',
    'Every frame …': 'ทุกเฟรม …',
    'Compare fits': 'เทียบวิธีฟิต',
    'a drop hanging from the needle': 'หยดแขวนที่ปลายเข็ม',
    'chosen for you: the largest drop': 'เลือก|ให้|เอง: หยด|ที่|ใหญ่|ที่สุด',
    'One picture is measured, and the shape gives γ best when the drop is large, just before it falls. DropIX looks for that frame when the video opens. Change it only if you want another drop. Every drop and Batch do not use it.':
        'การ|วัด|ใช้|ภาพ|เดียว และ|รูปทรง|หยด|ให้|ค่า γ ดี|ที่สุด|เมื่อ|หยด|ใหญ่ ก่อน|จะ|หลุด|เล็กน้อย DropIX หา|เฟรม|นี้|ให้|เอง|เมื่อ|เปิด|วิดีโอ เปลี่ยน|เฉพาะ|เมื่อ|อยาก|วัด|หยด|อื่น ส่วน "ทุก|หยด" และ Batch ไม่|ใช้|ขั้น|นี้',
    'Crop the drop with the needle': 'ครอปหยดให้ติดเข็ม',
    'keep the needle in the box': 'ต้องมีเข็มอยู่ในกรอบ',
    'To draw it yourself: drag a box around the drop AND the needle above it. Keep a piece of needle at least as long as the needle is wide (2–3 times is better), and some white on both sides and below.':
        'ถ้า|จะ|วาด|เอง: ลาก|กรอบ|ให้|คลุม|ทั้ง|หยด และ เข็ม|ที่อยู่|ด้านบน ให้|ติด|เข็มยาว|อย่าง|น้อย|เท่า|ความ|กว้าง|ของ|เข็ม (2–3 เท่า|จะ|ดีกว่า) และ|เหลือ|พื้น|ขาว|ด้าน|ข้าง|ทั้งสอง|กับ|ด้านล่าง',
    'Why: the needle width gives the scale (px → mm), and the drop starts where the needle ends. Without the needle γ is wrong.':
        'เพราะ: ความ|กว้าง|เข็ม|ใช้|เป็น|สเกล (px → mm) และ|หยด|เริ่ม|ตรง|ที่|เข็ม|สิ้นสุด ถ้า|ไม่|ติด|เข็ม ค่า γ จะ|ผิด',
    'The video shows all its frames in one picture, so the largest drop is in it, and a box is drawn for you. Check it, then press Crop.':
        'ภาพ|วิดีโอ|ตอน|นี้|รวม|ทุก|เฟรม|ไว้|ใน|ภาพ|เดียว จึง|เห็น|หยด|ใหญ่|ที่สุด และ|วาด|กรอบ|ให้|แล้ว ตรวจ|กรอบ|แล้ว|กด|ครอป',
    'All frames in one picture': 'รวมทุกเฟรมในภาพเดียว',
    'Open the video first; the picture is ready a few seconds later': 'เปิด|วิดีโอ|ก่อน ภาพ|รวม|จะ|พร้อม|ใน|ไม่กี่|วินาที',
    'Turn to vertical': 'หมุนให้ตั้งตรง',
    'Select the drop': 'เลือกหยด',
    'Auto rotate': 'หมุนอัตโนมัติ',
    'Reset': 'คืนค่า',
    'Needle and liquid': 'เข็มและของเหลว',
    'needle OD, Δρ': 'OD ของเข็ม, Δρ',
    'Needle OD (mm)': 'OD ของเข็ม (mm)',
    'OD = outer diameter of the needle. Measure it: 1 % off here is 2 % off in γ.':
        'OD = เส้นผ่านศูนย์กลาง|ภายนอก|ของ|เข็ม ควร|วัด|จริง: ผิด 1 % ตรงนี้ γ จะ|ผิด 2 %',
    'Scale from the needle width': 'หาสเกลจากความกว้างเข็ม',
    'Scale by hand': 'ตั้งสเกลเอง',
    'Real distance (mm)': 'ระยะจริง (mm)',
    'Click 2 points': 'คลิก 2 จุด',
    'Box on the needle': 'ลากกรอบที่เข็ม',
    'Set the scale': 'ตั้งสเกล',
    'Two-diameter constants': 'ค่าคงที่|ของ|วิธี|สอง|เส้นผ่านศูนย์กลาง',
    'Exact fit (a 0.3136, b -2.636)': 'ฟิตแม่นตรง (a 0.3136, b -2.636)',
    'Custom': 'กำหนดเอง',
    'Measure the surface tension': 'วัดแรงตึงผิว',
    'Young–Laplace fit': 'ฟิต Young–Laplace',
    'Fit Young–Laplace profile': 'ฟิตรูปทรง Young–Laplace',
    'Two-diameter (DE, DS)': 'สอง|เส้นผ่านศูนย์กลาง (DE, DS)',
    'Two-diameter': 'สองเส้นผ่านศูนย์กลาง',
    'Every drop of the video': 'วัดทุกหยดในวิดีโอ',
    'mean ± s.d., γ over time': 'ค่าเฉลี่ย ± s.d., γ ตามเวลา',
    'Every drop': 'ทุกหยด',
    'every drop': 'ทุกหยด',
    'Also the rest of each drop': 'วัดช่วงอื่นของหยดด้วย',
    'Fits all frames (slow): shows how γ changes while a drop grows. The result stays the same.':
        'ฟิต|ทุก|เฟรม (ช้า): เห็น|ว่า γ เปลี่ยน|อย่างไร|ตอน|หยด|กำลัง|โต ผล|ที่|รายงาน|เหมือน|เดิม',
    'No drop was measured: crop the drop with a piece of needle above it': 'วัด|หยด|ไม่|ได้: ครอป|หยด|ให้|ติด|เข็ม|ด้านบน|ด้วย',
    'Stopped before the end: only the drops measured so far.': 'หยุด|ก่อน|จบ: มี|เฉพาะ|หยด|ที่|วัด|แล้ว',
    'every n-th frame': 'ทุก ๆ กี่เฟรม',
    'Every frame': 'ทุกเฟรม',
    'every frame': 'ทุกเฟรม',
    'Stop': 'หยุด',
    'Many videos → isotherm / CMC': 'หลายวิดีโอ → ไอโซเทอม / CMC',
    'a drop on the tilting stage': 'หยดบนแท่นเอียง',
    'Settings': 'ตั้งค่า',
    'Brightness jump': 'ความสว่างเปลี่ยน',
    'Brightness jump used:': 'ใช้การเปลี่ยนความสว่าง:',
    'base': 'ฐาน',
    'height': 'ความสูง',
    'status': 'สถานะ',
    'side': 'ด้าน',
    'volume': 'ปริมาตร',
    'Picture': 'ภาพ',
    'Table log': 'บันทึกมุมแท่น',
    'Speed': 'ความเร็ว',
    'two-diameter': 'สองเส้นผ่านศูนย์กลาง',
    'contact line or brightness': 'เส้นสัมผัส หรือ ความสว่าง',
    'Tilt and more settings: top of the panel.': 'มุม|เอียง|และ|ตัวเลือก|เพิ่ม: ด้านบน|ของ|แผง',
    'OK ✓': 'ตกลง ✓',
    'Find the sliding angle': 'หามุมไถล',
    'the tilt when the drop rolls off': 'มุมเอียงตอนหยดไถลออก',
    'Find SA': 'หา SA',
    'Several videos': 'หลายวิดีโอ',
    'one table': 'รวมเป็นตารางเดียว',
    'Several videos …': 'หลายวิดีโอ …',
    'table, plot, frame': 'ตาราง, กราฟ, เฟรม',
    'Table (CSV) …': 'ตาราง (CSV) …',
    'Plot (PNG) …': 'กราฟ (PNG) …',
    'Frame (PNG) …': 'เฟรม (PNG) …',
    'looking for the largest drop …': 'กำลังหาหยดที่ใหญ่ที่สุด …',
    'not found by itself: move the slider under the video to a large drop':
        'หา|ให้|เอง|ไม่|ได้: เลื่อน|แถบ|ใต้|วิดีโอ|ไป|ที่|หยด|ใหญ่',
    'no video yet': 'ยังไม่มีวิดีโอ',
    'Original video': 'วิดีโอต้นฉบับ',
    'Analysed': 'ภาพที่วิเคราะห์',
    'Clear marks': 'ลบเส้นที่วาด',
    'no scale': 'ยังไม่มีสเกล',
    'working …': 'กำลังทำงาน …',
    'Sliding angle of a tilting-stage video': 'มุมไถลจากวิดีโอแท่นเอียง',
    'Contact angle of every frame': 'มุมสัมผัสทุกเฟรม',
    'Batch pendant drop → isotherm / CMC': 'Batch หยดแขวน → ไอโซเทอม / CMC',
    'About DropIX': 'เกี่ยวกับ DropIX',
    'Close': 'ปิด',
    'Contact angle  ·  sliding angle  ·  surface tension, from pictures and videos of drops':
        'มุม|สัมผัส  ·  มุม|ไถล  ·  แรง|ตึง|ผิว จาก|ภาพ|และ|วิดีโอ|ของ|หยด|ของเหลว',
    'Formerly DropYod / YodYod; the successor of CASTA v2 (Contact Angle & Surface Tension Analyzer).':
        'เดิมชื่อ DropYod / YodYod พัฒนาต่อจาก CASTA v2 (Contact Angle & Surface Tension Analyzer)',
    'Department of Chemistry, Faculty of Science, Burapha University, Thailand':
        'ภาควิชา|เคมี คณะวิทยาศาสตร์ มหาวิทยาลัยบูรพา',
    'Software: PolyForm Noncommercial 1.0.0  ·  documentation and images: CC BY-NC 4.0':
        'ซอฟต์แวร์: PolyForm Noncommercial 1.0.0  ·  เอกสาร|และ|ภาพ: CC BY-NC 4.0',
    'If you use DropIX in your work, please cite it (CITATION.cff).':
        'หากใช้ DropIX ในผลงาน โปรดอ้างอิง (CITATION.cff)',
    'fit rms': 'rms ของการฟิต',
    'frames': 'เฟรม',
    'first': 'ค่าแรก',
    'last': 'ค่าสุดท้าย',
    'min / max': 'ต่ำสุด / สูงสุด',
    's.d. of the drops': 's.d. ระหว่างหยด',
    'edge left out (glare)': 'ขอบที่ไม่นับ (แสงสะท้อน)',
    'drops': 'จำนวนหยด',
    'drops (nd)': 'จำนวนหยด (nd)',
    'frames (n)': 'จำนวนเฟรม (n)',
    'mean of the frames': 'ค่าเฉลี่ยรายเฟรม',
    'small drops left out': 'หยดเล็กที่ไม่นับ',
    'lowest / highest drop': 'หยดต่ำสุด / สูงสุด',
    'frames fitted': 'เฟรมที่ฟิตได้',
    'one drop only': 'มีหยดเดียว',
    'scale': 'สเกล',
    'left': 'ซ้าย',
    'right': 'ขวา',
    'baseline': 'เส้นฐาน',
    'hysteresis': 'ฮิสเทรีซิส',
    'stage speed': 'ความเร็วแท่น',
    'tilt from': 'มุมเอียงจาก',
    'brightness jump': 'ความสว่างเปลี่ยน',
    'contact line': 'เส้นสัมผัส',
    'brightness only': 'ความสว่างอย่างเดียว',
    'both lines move': 'เริ่มเคลื่อนทั้งสองเส้น',
    'keeps sliding': 'ไถลต่อเนื่อง',
    'no angle': 'หามุมไม่ได้',
    'Every frame: the same fit on each frame; the mean is shown.':
        'ทุก|เฟรม: ใช้|วิธี|ฟิต|เดียวกัน|ทุก|เฟรม แล้ว|แสดง|ค่าเฉลี่ย',
    'two-diameter (DE, DS), outline from the threshold':
        'สอง|เส้นผ่านศูนย์กลาง (DE, DS) ขอบ|จาก|การ|แบ่ง|ขาว|ดำ',
    'two-diameter (DE, DS), sub-pixel outline': 'สอง|เส้นผ่านศูนย์กลาง (DE, DS) ขอบ|ละเอียด|กว่า|พิกเซล',
    'ISO 19403-7 roll-off': 'ไถลตาม ISO 19403-7',
    'Contact line (ISO 19403-7)': 'เส้นสัมผัส (ISO 19403-7)',
    'θ over time: no angle in the other frames': 'θ ตามเวลา: เฟรม|อื่น|หา|มุม|ไม่|ได้',
    'Open the video and crop the drop with the needle at the top first (step 3)':
        'เปิด|วิดีโอ แล้ว|ครอป|หยด|ให้|ติด|เข็ม|ด้านบน|ก่อน (ขั้น|ที่ 3)',
    'Every n-th frame and the needle OD must be numbers': 'จำนวน|เฟรม|ที่|เว้น|และ OD ของ|เข็ม|ต้อง|เป็น|ตัวเลข',
    'Needle OD must be a number (mm)': 'OD ของ|เข็ม|ต้อง|เป็น|ตัวเลข (mm)',
    'Load a video and crop the drop first.': 'เปิดวิดีโอและครอปหยดก่อน',
    'Load a video and crop the drop (needle at the top of the crop) first.':
        'เปิด|วิดีโอ|และ|ครอป|หยด|ให้|ติด|เข็ม|ด้านบน|ก่อน',
    'Load a video and crop first': 'เปิดวิดีโอและครอปก่อน',
    'Open a video first': 'เปิดวิดีโอก่อน',
    'Open a video first (and crop the drop with some of the sample below it)':
        'เปิด|วิดีโอ|ก่อน (และ|ครอป|หยด|ให้|ติด|ตัวอย่าง|ด้านล่าง|ด้วย)',
    'Run Cal Drop Edge first': 'กด "หาขอบหยด" ก่อน',
    'Apply Baseline first': 'กด "ใช้เส้นฐานนี้" ก่อน',
    'Not enough points for polynomial fit': 'จุดไม่พอสำหรับฟิตพหุนาม',
    'Set Scale!': 'ตั้งสเกลก่อน!',
    'Set 2 points first': 'คลิก 2 จุดก่อน',
    'No object found': 'ไม่พบหยดในภาพ',
    'No reference frame found.': 'ไม่มีเฟรมอ้างอิง',
    'Please load a video first.': 'เปิดวิดีโอก่อน',
    'Differential Mode': 'โหมดภาพผลต่าง',
    'Time must be in mm:ss:ms format': 'เวลา|ต้อง|เป็น|รูปแบบ mm:ss:ms',
    'Please enter time in mm:ss:ms format, for example 00:07:000': 'ใส่เวลาแบบ mm:ss:ms เช่น 00:07:000',
    'Please enter a frame number such as 1, 25, or 300': 'ใส่เลขเฟรม เช่น 1, 25 หรือ 300',
    'Time is out of range': 'เวลาเกินความยาววิดีโอ',
    'Invalid Time': 'เวลาไม่ถูกต้อง',
    'Invalid Frame': 'เลขเฟรมไม่ถูกต้อง',
    'Err': 'ผิดพลาด',
    'Error': 'ผิดพลาด',
    'Failed': 'ไม่สำเร็จ',
    'Success': 'สำเร็จ',
    'Warning': 'คำเตือน',
    'Copied to clipboard.': 'คัดลอกแล้ว',
    'Image copied.': 'คัดลอกภาพแล้ว',
    'No results.': 'ยังไม่มีผล',
    'No results to save.': 'ยังไม่มีผลให้บันทึก',
    'Compare all fits': 'เทียบทุกวิธีฟิต',
    'Compare all fits (edited edge points)': 'เทียบ|ทุก|วิธี|ฟิต (จุด|ขอบ|ที่|แก้|แล้ว)',
    'Crop so that the needle enters from the top on a bright background.':
        'ครอป|ให้|เข็ม|เข้า|มาจาก|ด้านบน|บน|พื้น|สว่าง',
    'Results': 'ผลการวัด',
    'No result yet': 'ยังไม่มีผล',
    'No results yet': 'ยังไม่มีผล',
    'Choose a method on the left, open a video and run it.':
        'เลือก|วิธีวัด|ทางซ้าย เปิด|วิดีโอ แล้ว|เริ่ม|วัด',
    'Copy picture': 'คัดลอกภาพ',
    'Save picture': 'บันทึกภาพ',
    'Append this result to a CSV file …': 'เพิ่มผลนี้ลงไฟล์ CSV …',
    'This session': 'ผลรอบนี้',
    'Result': 'ผล',
    'Video': 'วิดีโอ',
    'Copy table': 'คัดลอกตาราง',
    'Save CSV': 'บันทึก CSV',
    'Clear': 'ล้าง',
    'Over time': 'ค่าตามเวลา',
    'Every frame (contact angle), every drop (surface tension), a sliding angle, or a batch puts its values against time here.':
        'ผล|ของ|ทุก|เฟรม (มุม|สัมผัส) ทุก|หยด (แรง|ตึง|ผิว) มุม|ไถล หรือ Batch จะ|แสดง|เทียบ|กับ|เวลา|ที่นี่',
    'How it works': 'หลักการ',
    'Read more': 'อ่านเพิ่ม',
    'hide': 'ซ่อน',
    'show': 'แสดง',
    'How DropIX measures it': 'DropIX วัดอย่างไร',
    'Symbols': 'สัญลักษณ์',
    'What you can choose': 'ตัวเลือกที่มี',
    'Good to know': 'ควรรู้',
    'References': 'เอกสารอ้างอิง',
    'frame': 'เฟรม',
    'note': 'หมายเหตุ',
    'drop': 'หยด',
    'age (s)': 'อายุ (s)',
    'θ left': 'θ ซ้าย',
    'θ right': 'θ ขวา',
    'θ mean': 'θ เฉลี่ย',
    'base px': 'ฐาน px',
    'height px': 'สูง px',
    'tilt (°)': 'มุมเอียง (°)',
    'x left px': 'x ซ้าย px',
    'x right px': 'x ขวา px',
    'Batch pendant drop (full Young–Laplace fit)': 'Batch หยดแขวน (ฟิต Young–Laplace เต็มรูป)',
    'at drop age (0–1)': 'อายุหยด (0–1)',
    'drops per video': 'หยด/วิดีโอ',
    'max rms (px)': 'rms สูงสุด (px)',
    'Only the crop box of the main window': 'ใช้|เฉพาะ|กรอบ|ครอป|ของ|หน้า|หลัก',
    'Leave out outlier drops (3 s.d.)': 'ตัดหยดที่ผิดปกติ (3 s.d.)',
    'drops per video 0 = all · Gibbs n 2 = ionic surfactant':
        'จำนวน|หยด 0 = ทุก|หยด · Gibbs n 2 = สาร|ลด|แรง|ตึง|ผิว|แบบ|มี|ประจุ',
    'Run the batch, then: Drops of a video · γ vs drop age · Isotherm & CMC. They show here.':
        'รัน Batch ก่อน แล้ว|กด: หยด|ใน|วิดีโอ · γ กับ|อายุ|หยด · ไอ|โซ|เทอม|และ CMC ผล|จะ|ขึ้น|ที่นี่',
    'Plots': 'กราฟ',
    'Run batch': 'เริ่ม Batch',
    'Add videos': 'เพิ่มวิดีโอ',
    'Remove': 'เอาออก',
    'Set for selected': 'ตั้งให้ที่เลือก',
    'From file names': 'จากชื่อไฟล์',
    'Drops of a video': 'หยดในวิดีโอ',
    'γ vs drop age': 'γ กับอายุหยด',
    'Isotherm & CMC': 'ไอโซเทอมและ CMC',
    'Isotherm and CMC': 'ไอโซเทอมและ CMC',
    'Drops CSV': 'CSV รายหยด',
    'Summary CSV': 'CSV สรุป',
    'Copy summary': 'คัดลอกสรุป',
    'Save session': 'บันทึกงาน',
    'Load session': 'เปิดงานเดิม',
    'conc (mM)': 'c (mM)',
    'conc (mM):': 'ความเข้มข้น (mM):',
    'n drops': 'n หยด',
    'video': 'วิดีโอ',
    'click a drop to see its contour (green) and the fitted Young–Laplace profile (red)':
        'คลิก|หยด|เพื่อ|ดู|ขอบ (เขียว) และ|เส้น|ฟิต Young–Laplace (แดง)',
    'γ against drop age': 'γ กับอายุหยด',
    'Select pendant-drop videos': 'เลือกวิดีโอหยดแขวน',
    'Add at least one video': 'เพิ่ม|วิดีโอ|อย่าง|น้อย|หนึ่ง|ไฟล์',
    'Select a video that has results': 'เลือกวิดีโอที่มีผลแล้ว',
    'Need at least 5 concentrations with results': 'ต้อง|มีผล|อย่าง|น้อย 5 ความ|เข้มข้น',
    'Enter a concentration in mM': 'ใส่ความเข้มข้นเป็น mM',
    'DropIX — check the data': 'DropIX — ตรวจข้อมูล',
    'Sliding angle (tilting stage)': 'มุมไถล (แท่นเอียง)',
    'Crop the drop': 'ครอปหยด',
    'no crop': 'ไม่ครอป',
    'Copy results': 'คัดลอกผล',
    'More settings': 'ตัวเลือกเพิ่ม',
    '(empty = from the video)': '(ว่าง = ตามวิดีโอ)',
    '(empty = to the end)': '(ว่าง = ถึงจบ)',
    'Sliding angle: –': 'มุมไถล: –',
    'Sliding angle: none': 'มุมไถล: หาไม่ได้',
    'Video …': 'วิดีโอ …',
    'Tilt from': 'มุมเอียงจาก',
    'or needle OD (mm)': 'หรือ OD ของเข็ม (mm)',
    'Track with': 'ติดตามด้วย',
    'angles with': 'หามุมด้วย',
    'Line fit from (°)': 'ฟิตเส้นจาก (°)',
    'Stage edge strip (px)': 'แถบขอบแท่น (px)',
    'Speed mode: °/s': 'โหมดความเร็ว: °/s',
    'start (s)': 'เริ่มที่ (s)',
    'Save plot PNG': 'บันทึกกราฟ PNG',
    'Save frame PNG': 'บันทึกเฟรม PNG',
    'sliding frame': 'เฟรมที่ไถล',
    '[no video: open one in the main window or here]': '[ยัง|ไม่|มี|วิดีโอ: เปิด|ใน|หน้า|หลัก|หรือ|ที่นี่]',
    'drag a box around the drop with some of the sample below it (first frame)':
        'ลาก|กรอบ|รอบ|หยด|ให้|ติด|ตัวอย่าง|ด้านล่าง|ด้วย (เฟรม|แรก)',
    'γ, ρ: for the Furmidge check of the force that holds the drop.':
        'γ, ρ: ใช้|ตรวจ|แรง|ยึด|หยด|ตาม|สมการ Furmidge',
    'Enter the speed of the stage (deg/s) and the time it starts':
        'ใส่|ความเร็ว|แท่น (องศา/วินาที) และ|เวลา|ที่|เริ่ม|เอียง',
    'No plot yet': 'ยังไม่มีกราฟ',
    'Back to the video': 'กลับไปที่วิดีโอ',
    'Double-click a row to see that video, its plot and its frames.':
        'ดับเบิล|คลิก|แถว|เพื่อ|ดู|วิดีโอ กราฟ และ|เฟรม|ของ|ไฟล์|นั้น',
    'Both move': 'เคลื่อนทั้งคู่',
    'Keeps sliding': 'ไถลต่อเนื่อง',
    'ISO roll-off': 'ไถลตาม ISO',
    'Warnings / error': 'คำเตือน / ข้อผิดพลาด',
    'How': 'วิธี',
    'stopping ...': 'กำลังหยุด ...',
    'stopping after the current frame ...': 'จะหยุดหลังเฟรมนี้ ...',
    'results copied to the clipboard': 'คัดลอกผลแล้ว',
    'summary copied to clipboard': 'คัดลอกสรุปแล้ว',
    'table copied to the clipboard': 'คัดลอกตารางแล้ว',
    'table copied to the clipboard (paste into Excel)': 'คัดลอก|ตาราง|แล้ว (วาง|ใน Excel ได้)',
    'Contact angle of every frame (automatic)': 'มุม|สัมผัส|ทุก|เฟรม (อัตโนมัติ)',
    'Video and settings': 'วิดีโอและการตั้งค่า',
    'every': 'ทุก',
    'frame(s), from frame': 'เฟรม จากเฟรม',
    'to': 'ถึง',
    'use the crop, turn and brightness of the main window': 'ใช้การ|ครอป การ|หมุน และ|ความสว่าง|ของ|หน้า|หลัก',
    'Analyze all frames': 'วิเคราะห์ทุกเฟรม',
    'Baseline': 'เส้นฐาน',
    'Scale (px/mm, optional)': 'สเกล (px/mm, ไม่บังคับ)',
    'gives the base diameter and height in mm and the drop volume in µL':
        'จะ|ได้|เส้นผ่านศูนย์กลาง|ฐาน|และ|ความสูง|เป็น mm และ|ปริมาตร|หยด|เป็น µL',
    'Show selected frame': 'แสดงเฟรมที่เลือก',
    'Use the selected fit': 'ใช้วิธีฟิตที่เลือก',
    'θ left (°)': 'θ ซ้าย (°)',
    'θ right (°)': 'θ ขวา (°)',
    'θ mean (°)': 'θ เฉลี่ย (°)',
    'vs recommended': 'ต่างจากที่แนะนำ',
    'What it is / note': 'คำอธิบาย / หมายเหตุ',
    'No fit gave an angle': 'ไม่มีวิธีฟิตใดหามุมได้',
    'Set B1, B2 and press Apply Baseline in the main window first':
        'ตั้ง B1, B2 แล้ว|กด "ใช้|เส้น|ฐาน|นี้" ใน|หน้า|หลัก|ก่อน',
    'Fits the whole outline of the hanging drop to the Young–Laplace equation: γ and the Bond number. Pieces of the edge with reflected light are left out (orange). Scale from the needle in the same picture. Recommended.':
        'ฟิต|ขอบ|ทั้งหมด|ของ|หยด|แขวน|กับ|สมการ Young–Laplace ได้ γ และ Bond number ไม่|นับ|ขอบ|ช่วง|ที่|มี|แสง|สะท้อน (สี|ส้ม) สเกล|มาจาก|เข็ม|ใน|ภาพ|เดียวกัน แนะนำ|ให้|ใช้|วิธี|นี้',
    'γ from two widths: the widest (DE) and the one DE above the bottom (DS), with the Bashforth–Adams table fit. A quick check; needs a scale.':
        'หา γ จาก|ความ|กว้าง|สอง|ค่า: จุด|กว้าง|สุด (DE) และ|ที่|ระยะ DE เหนือ|ก้น|หยด (DS) โดย|ใช้|ค่า|จาก|ตาราง Bashforth–Adams ใช้|ตรวจสอบ|เร็ว ๆ และ|ต้อง|มี|สเกล',
    'Finds where each drop starts and falls from the position of its lowest point, and fits only the frames at 75–95 % of its life, when it is large and still at rest. The result is the mean of the drops ± s.d. (nd = drops, n = frames).':
        'หา|จุด|เริ่ม|และ|จุด|หลุด|ของ|แต่ละ|หยด|จาก|ตำแหน่ง|ปลาย|หยด แล้ว|ฟิต|เฉพาะ|เฟรม|ที่ 75–95 % ของ|อายุ|หยด ซึ่ง|หยด|ใหญ่|และ|ยัง|นิ่ง ผล|คือ|ค่าเฉลี่ย|ราย|หยด ± s.d. (nd = จำนวน|หยด, n = จำนวน|เฟรม)',
    'Uses the crop of step 3.': 'ใช้กรอบครอปของขั้นที่ 3',
    'Every drop in many videos at one drop age; γ against ln c gives the CMC and the surface excess.':
        'วัด|ทุก|หยด|ใน|หลาย|วิดีโอ|ที่|อายุ|หยด|เดียวกัน กราฟ γ กับ ln c ให้|ค่า CMC และ surface excess',
    'Fits the whole outline to the Young–Laplace equation, gravity included. Most accurate for any drop size. Recommended. [DSA4: Young-Laplace]':
        'ฟิต|ขอบ|ทั้งหมด|กับ|สมการ Young–Laplace โดยรวม|แรงโน้มถ่วง แม่น|ที่สุด|สำหรับ|หยด|ทุก|ขนาด แนะนำ|ให้|ใช้ [DSA4: Young-Laplace]',
    'Young–Laplace on the left and the right half apart. For drops that are not symmetric: tilted stage, advancing / receding.':
        'Young–Laplace แยก|ครึ่ง|ซ้าย|และ|ขวา สำหรับ|หยด|ที่|ไม่|สมมาตร: แท่น|เอียง มุม|หน้า / มุม|หลัง',
    'A parabola along the edge near each contact point, left and right apart. [DSA4: Tangent]':
        'พาราโบลา|ตาม|ขอบ|ใกล้|จุดสัมผัส แยก|ซ้าย|ขวา [DSA4: Tangent]',
    'A cubic along a longer piece of edge near each contact point, stray points count less. [DSA4: Tangent-2]':
        'พหุนาม|กำลัง|สาม|ตาม|ขอบ|ช่วง|ยาว|ขึ้น|ใกล้|จุดสัมผัส จุด|ที่|หลุด|แนว|มี|น้ำหนัก|น้อยลง [DSA4: Tangent-2]',
    'Like Parabola, but stray edge points count less (Tukey weights).':
        'เหมือน Parabola แต่|จุด|ที่|หลุด|แนว|มี|น้ำหนัก|น้อยลง (Tukey weights)',
    'An ellipse fitted to each half of the outline on its own. [DSA4: Tangent-1]':
        'วงรี|ที่|ฟิต|แยก|แต่ละ|ครึ่ง|ของ|ขอบ [DSA4: Tangent-1]',
    'One ellipse through the whole outline. Reads low on big, flattened drops. [DSA4: Ellipse]':
        'วงรี|เดียว|ผ่าน|ขอบ|ทั้งหมด อ่าน|ต่ำกว่า|จริง|สำหรับ|หยด|ใหญ่|ที่|แบน [DSA4: Ellipse]',
    'A spherical cap, no gravity. Small drops only. [DSA4: Circle]':
        'ทรงกลม|ตัด ไม่|คิด|แรงโน้มถ่วง ใช้กับ|หยด|เล็ก|เท่านั้น [DSA4: Circle]',
    'θ from the height and base width of a spherical cap. Small drops only. [DSA4: Height-width]':
        'θ จาก|ความสูง|และ|ความ|กว้าง|ฐาน|ของ|ทรงกลม|ตัด ใช้กับ|หยด|เล็ก|เท่านั้น [DSA4: Height-width]',
    'Contact line (ISO 19403-7): follows the two points where the drop meets the stage. SA = the tilt when both have moved 1 mm.':
        'เส้นสัมผัส (ISO 19403-7): ติดตาม|สอง|จุด|ที่|หยด|แตะ|แท่น SA = มุม|เอียง|เมื่อ|ทั้งสอง|จุด|เคลื่อน|ไป 1 mm',
    'Brightness jump (ACS Omega 2022): SA = the tilt when the picture over the stage brightens as the drop leaves. Reads high for drops that slide slowly.':
        'ความสว่าง|เปลี่ยน (ACS Omega 2022): SA = มุม|เอียง|เมื่อ|ภาพ|เหนือ|แท่น|สว่าง|ขึ้น|เพราะ|หยด|ออก|ไป อ่าน|สูง|กว่า|จริง|สำหรับ|หยด|ที่|ไถล|ช้า',
    'the table log of DSA Camera if there is one, else the stage edge in the picture.':
        'ใช้|บันทึก|มุม|แท่น|ของ DSA Camera ถ้า|มี ไม่|มี|ก็|ใช้|ขอบ|แท่น|ใน|ภาพ',
    'the tilt of the stage edge, measured in every frame.': 'มุม|เอียง|ของ|ขอบ|แท่น วัด|ทุก|เฟรม',
    'the table angle DSA Camera saved with the video (_times.csv).':
        'มุม|แท่น|ที่ DSA Camera บันทึก|ไว้|กับ|วิดีโอ (_times.csv)',
    'the start time and stage speed (°/s) typed in More settings.':
        'เวลาเริ่ม|และ|ความเร็ว|แท่น (°/s) ที่|กรอก|ใน|ตัวเลือก|เพิ่ม',
    'A sessile drop on the sample. θ is the angle inside the liquid where the drop outline meets the baseline (the sample surface). Low θ: the liquid wets the surface; above 90°: it does not.':
        'หยด|ที่|วาง|บน|ตัวอย่าง θ คือ|มุม|ภายใน|ของเหลว ตรง|ที่|ขอบ|หยด|พบ|เส้น|ฐาน (ผิว|ตัวอย่าง) θ ต่ำ: ของเหลว|เปียก|ผิว สูง|กว่า 90°: ไม่|เปียก',
    'Young: the three tensions at the contact line': 'Young: แรง|ตึง|ผิว|ทั้ง|สาม|ที่|เส้นสัมผัส',
    'Young–Laplace: the shape of the whole drop (gravity flattens large drops)':
        'Young–Laplace: รูปทรง|ของ|หยด|ทั้ง|หยด (แรงโน้มถ่วง|ทำให้|หยด|ใหญ่|แบน)',
    'Height–width: a quick check for small drops': 'ความสูง–ความ|กว้าง: ตรวจ|เร็ว ๆ สำหรับ|หยด|เล็ก',
    'Baseline: the edge of the dark sample, a straight line fitted to a fraction of a pixel (it may be tilted); or two points B1, B2 that you click.':
        'เส้น|ฐาน: ขอบ|ของ|ตัวอย่าง|สีเข้ม ฟิต|เป็น|เส้นตรง|ละเอียด|กว่า|หนึ่ง|พิกเซล (เอียง|ได้) หรือ|ใช้|สอง|จุด B1, B2 ที่|คลิก|เอง',
    'The picture is turned so that the baseline is level.': 'หมุน|ภาพ|ให้|เส้น|ฐาน|อยู่|ใน|แนวนอน',
    'Drop: the dark shape standing on the baseline. The bright reflection inside is filled; the needle and anything touching the foot are cut off.':
        'หยด: รูปทรง|สีเข้ม|ที่ตั้ง|บน|เส้น|ฐาน เติม|แสง|สะท้อน|สว่าง|ด้านใน|ให้|เต็ม และ|ตัด|เข็ม|กับ|สิ่ง|ที่|แตะ|ฐาน|หยด|ออก',
    'Edge points to a fraction of a pixel, along rows and columns (steep and flat drops alike).':
        'หา|จุด|ขอบ|ละเอียด|กว่า|หนึ่ง|พิกเซล ทั้ง|ตาม|แถว|และ|ตาม|คอลัมน์ (ใช้ได้|ทั้ง|หยด|ชัน|และ|หยด|แบน)',
    'The fit you chose is put through the edge points; θ is read where it meets the baseline, on the left and on the right. θ over time: the same on up to 120 frames of the video.':
        'ฟิต|วิธี|ที่|เลือก|ผ่าน|จุด|ขอบ แล้ว|อ่าน θ ตรง|ที่|พบ|เส้น|ฐาน ทั้ง|ซ้าย|และ|ขวา θ ตามเวลา: ทำ|แบบ|เดียวกัน|สูงสุด 120 เฟรม|ของ|วิดีโอ',
    'contact angle, through the liquid (°)': 'มุม|สัมผัส วัด|ผ่าน|ของเหลว (°)',
    'liquid–vapour, solid–liquid and solid–vapour tensions (mN/m)':
        'แรง|ตึง|ผิว|ของเหลว–ไอ ของแข็ง–ของเหลว และ|ของแข็ง–ไอ (mN/m)',
    'the two principal radii of curvature of the outline': 'รัศมี|ความโค้ง|หลัก|สอง|ค่า|ของ|ขอบ|หยด',
    'pressure step across the surface, at the apex': 'ผลต่าง|ความดัน|ข้าม|ผิว ที่|ยอด|หยด',
    'density difference, gravity, height from the apex': 'ผลต่าง|ความหนาแน่น แรงโน้มถ่วง ความสูง|จาก|ยอด|หยด',
    'height and base width of the drop': 'ความสูง|และ|ความ|กว้าง|ฐาน|ของ|หยด',
    'Young–Laplace is right for any drop size; Circle, Ellipse and Height–width read low for large drops (a 130° drop: Ellipse about 6° low).':
        'Young–Laplace ใช้ได้|กับ|หยด|ทุก|ขนาด ส่วน Circle, Ellipse และ Height–width อ่าน|ต่ำ|สำหรับ|หยด|ใหญ่ (หยด 130°: Ellipse ต่ำ|ไป|ราว 6°)',
    'Use L/R fits when the two sides differ (a tilted or pinned drop).':
        'ใช้|วิธี|ฟิต|แบบ L/R เมื่อ|สอง|ข้าง|ไม่|เท่ากัน (หยด|เอียง|หรือ|ถูก|ยึด)',
    'Let some of the sample show below the drop, so the baseline can be found.':
        'ให้|เห็น|ตัวอย่าง|ใต้|หยด|บ้าง เพื่อ|ให้หา|เส้น|ฐาน|ได้',
    'θ over time falls as a drop evaporates or soaks in: read θ soon after placing the drop, or follow it.':
        'θ จะ|ลดลง|ตามเวลา|เมื่อ|หยด|ระเหย|หรือ|ซึม: อ่าน θ ทัน|ทีหลัง|วาง|หยด หรือ|ติดตาม|ตามเวลา',
    'A pendant drop hangs from a needle. Surface tension pulls it round, gravity pulls it long: from its shape and the density difference, γ is found. The needle OD gives the scale.':
        'หยด|แขวน|ที่|ปลาย|เข็ม แรง|ตึง|ผิว|ดึง|ให้|กลม แรงโน้มถ่วง|ดึง|ให้|ยาว จาก|รูปทรง|และ|ผลต่าง|ความหนาแน่น|จึง|หา γ ได้ โดย OD ของ|เข็ม|ให้|สเกล',
    'Young–Laplace along the outline': 'Young–Laplace ตามขอบหยด',
    'fit of the whole outline gives R₀ and β': 'ฟิตขอบทั้งหมดได้ R₀ และ β',
    'Two-diameter (selected plane): 1/H from S': 'สอง|เส้นผ่านศูนย์กลาง: หา 1/H จาก S',
    'The frame: DropIX takes the largest drop, late in its life (90 % of the time to detach); change it if needed.':
        'เฟรม: DropIX เลือก|หยด|ที่|ใหญ่|ที่สุด ช่วง|ท้าย|ของ|อายุ|หยด (90 % ของ|เวลา|จน|หลุด) เปลี่ยน|ได้|ถ้า|ต้องการ',
    'Crop the drop together with a piece of the needle above it (at least as long as it is wide).':
        'ครอป|หยด|ให้|ติด|เข็ม|ด้านบน (ยาว|อย่าง|น้อย|เท่า|ความ|กว้าง|เข็ม)',
    'Scale: the needle width is measured to a fraction of a pixel and set equal to its outer diameter.':
        'สเกล: วัด|ความ|กว้าง|เข็ม|ละเอียด|กว่า|หนึ่ง|พิกเซล แล้ว|เทียบ|กับ OD ของ|เข็ม',
    'The outline of the drop, to a fraction of a pixel, on both sides.':
        'หา|ขอบ|หยด|ทั้งสอง|ข้าง ละเอียด|กว่า|หนึ่ง|พิกเซล',
    'Young–Laplace fit: the equation is solved for apex radius R₀ and shape factor β and fitted to all edge points (least squares), without the pieces where reflected light makes a notch in the edge → γ. Two-diameter: D_E and D_S are read and 1/H = a·S^b.':
        'ฟิต Young–Laplace: แก้|สมการ|หา|รัศมี|ที่|ยอด R₀ และ|ตัวแปร|รูปทรง β แล้ว|ฟิต|กับ|จุด|ขอบ|ทั้งหมด (least squares) ยกเว้น|ช่วง|ที่|แสง|สะท้อน|ทำ|ให้|ขอบ|บุ๋ม → γ แบบ|สอง|เส้นผ่านศูนย์กลาง: อ่าน D_E และ D_S แล้ว 1/H = a·S^b',
    'Every drop: its start and its fall are found from its lowest point; γ is the mean of the drops ± s.d., each at 75–95 % of its life. Batch: many videos → γ against ln c → CMC.':
        'ทุก|หยด: หา|จุด|เริ่ม|และ|จุด|หลุด|จาก|ปลาย|หยด γ คือ|ค่าเฉลี่ย|ราย|หยด ± s.d. วัด|ที่ 75–95 % ของ|อายุ|แต่ละ|หยด Batch: หลาย|วิดีโอ → γ กับ ln c → CMC',
    'surface tension (mN/m)': 'แรงตึงผิว (mN/m)',
    'density of the liquid minus that of the air (kg/m³)': 'ความหนาแน่น|ของเหลว|ลบ|ของ|อากาศ (kg/m³)',
    '9.81 m/s²': '9.81 m/s²',
    'radius of curvature at the apex': 'รัศมีความโค้งที่ยอดหยด',
    'shape factor, Δρ g R₀² / γ (how much gravity stretches the drop)':
        'ตัวแปร|รูปทรง Δρ g R₀² / γ (แรงโน้มถ่วง|ยืด|หยด|แค่|ไหน)',
    'largest width, and width at height D_E above the apex':
        'ความ|กว้าง|สุด และ|ความ|กว้าง|ที่|ระยะ D_E เหนือ|ยอด|หยด',
    'from S: a·S^b with a = 0.3136, b = −2.636 (fit to the Bashforth–Adams tables)':
        'จาก S: a·S^b โดย a = 0.3136, b = −2.636 (ฟิตกับตาราง Bashforth–Adams)',
    'The drop must be large enough to be stretched by gravity (β above about 0.2): a small round drop gives γ with a large error.':
        'หยด|ต้อง|ใหญ่|พอให้|แรงโน้มถ่วง|ยืด|ได้ (β มากกว่า|ราว 0.2): หยด|เล็ก|กลม|ให้ γ คลาดเคลื่อน|มาก',
    'Enter the right needle OD and Δρ: γ goes with Δρ and with the square of the scale.':
        'ใส่ OD ของ|เข็ม|และ Δρ ให้|ถูก: γ แปรผันตรง|กับ Δρ และ|กับ|กำลัง|สอง|ของ|สเกล',
    'Keep the needle vertical and the background evenly bright.':
        'ให้|เข็ม|ตั้งตรง|และ|พื้น|หลัง|สว่าง|สม่ำเสมอ',
    'Surfactants lower γ with time as they reach the surface: use Every drop with “Also the rest of each drop” to see it.':
        'สาร|ลด|แรง|ตึง|ผิว|ทำให้ γ ลดลง|ตาม|เวลา|เมื่อ|มา|ถึง|ผิว: ใช้ "ทุก|หยด" และ|เปิด "วัด|ช่วง|อื่น|ของ|หยด|ด้วย" เพื่อ|ดู',
    'A drop sits on a stage that tilts slowly. The sliding angle SA is the tilt at which the drop starts to move. Low SA: the drop rolls off easily (a slippery or self-cleaning surface).':
        'หยด|วาง|บน|แท่น|ที่|ค่อย ๆ เอียง มุม|ไถล SA คือ|มุม|เอียง|ที่|หยด|เริ่ม|เคลื่อน SA ต่ำ: หยด|ไถล|ออก|ง่าย (ผิว|ลื่น|หรือ|ทำความสะอาด|ตัวเอง)',
    'Furmidge: gravity along the stage against the pinning force':
        'Furmidge: แรงโน้มถ่วง|ตาม|แนว|แท่น|เทียบ|กับ|แรง|ยึด|หยด',
    'tilt of the stage against time (fitted)': 'มุม|เอียง|ของ|แท่น|ตามเวลา (จาก|การ|ฟิต)',
    'Tilt of every frame: the straight edge of the stage in a strip along the side and top of the picture (to a fraction of a degree), or the table log of DSA Camera, or speed × time.':
        'มุม|เอียง|ทุก|เฟรม: ใช้|ขอบ|ตรง|ของ|แท่น|ใน|แถบ|ด้าน|ข้าง|และ|ด้านบน|ของ|ภาพ (ละเอียด|กว่า|หนึ่ง|องศา) หรือ|บันทึก|มุม|แท่น|ของ DSA Camera หรือ ความเร็ว × เวลา',
    'A straight line α = v (t − t₀) through the tilt gives the speed and the start.':
        'เส้นตรง α = v (t − t₀) ผ่าน|มุม|เอียง ให้|ความเร็ว|และ|เวลาเริ่ม',
    'Brightness jump (published method): the frame where the picture changes most as the drop leaves.':
        'ความสว่าง|เปลี่ยน (วิธี|ที่|ตีพิมพ์): เฟรม|ที่|ภาพ|เปลี่ยน|มาก|ที่สุด|เมื่อ|หยด|ออก|ไป',
    'Contact line (ISO 19403-7): both three-phase points are followed; SA is the tilt when both have moved 1 mm downhill from where they were at rest.':
        'เส้นสัมผัส (ISO 19403-7): ติดตาม|จุดสัมผัส|ทั้งสอง SA คือ|มุม|เอียง|เมื่อ|ทั้งสอง|จุด|เลื่อน|ลง 1 mm จาก|ตำแหน่ง|นิ่ง',
    'Just before sliding: advancing θ_A (front) and receding θ_R (rear) angles, and the Furmidge check.':
        'ก่อน|ไถล: มุม|หน้า θ_A และ|มุม|หลัง θ_R พร้อม|ตรวจ|ด้วย|สมการ Furmidge',
    'tilt of the stage (°); SA is α when the drop goes': 'มุม|เอียง|ของ|แท่น (°) SA คือ α ตอนที่|หยด|ไป',
    'weight of the drop (ρ × volume × g)': 'น้ำหนักหยด (ρ × ปริมาตร × g)',
    'advancing (front) and receding (rear) contact angles':
        'มุม|สัมผัส|หน้า (advancing) และ|หลัง (receding)',
    'width of the drop base': 'ความกว้างฐานหยด',
    'shape factor of the contact line (about 1 to π/2)': 'ตัวแปร|รูปทรง|ของ|เส้นสัมผัส (ราว 1 ถึง π/2)',
    'speed and start time of the stage': 'ความเร็ว|และ|เวลาเริ่ม|ของ|แท่น',
    'The 1 mm needs a scale: px/mm, the needle OD, the calibration in _info.json, or the dosed volume.':
        'ระยะ 1 mm ต้อง|มี|สเกล: px/mm, OD ของ|เข็ม, ค่าปรับ|เทียบ|ใน _info.json หรือ|ปริมาตร|ที่|หยด',
    'Tilt slowly (1–5 °/s) and keep the drop well inside the picture as the stage turns.':
        'เอียง|ช้า ๆ (1–5 °/s) และ|ให้|หยด|อยู่|ใน|ภาพ|ตลอด|ขณะ|แท่น|หมุน',
    'The same drop volume for every sample: SA falls as the drop gets heavier.':
        'ใช้|ปริมาตร|หยด|เท่ากัน|ทุก|ตัวอย่าง: SA ลดลง|เมื่อ|หยด|หนัก|ขึ้น',
    'A large gap between the brightness and the contact-line SA: the drop crept before it left.':
        'ถ้า SA จาก|ความสว่าง|กับ|จาก|เส้นสัมผัส|ต่างกัน|มาก: หยด|คืบ|ก่อน|จะ|ไถล|ออก',
}

# texts with numbers or names in them: {1} is the first group, translated too when it is a known text
PATTERNS = [(re.compile(a), b) for a, b in [
    (r"([^:\n]+):  (\S.*)", '{1}:  {2}'),
    (r"(.+) \(needle (.+)\)", '{1} (เข็ม {2})'),
    (r"(.+?)  \(optional\)", '{1}  (ไม่บังคับ)'),
    (r"(.+): steps", '{1}: ขั้นตอน'),
    (r"How it works: (.+)", 'หลักการ: {1}'),
    (r"frame (\d+) · (.+)", 'เฟรม {1} · {2}'),
    (r"frame (\d+)", 'เฟรม {1}'),
    (r"chosen for you", 'เลือกให้เอง'),
    (r"(\d+) frames?", '{1} เฟรม'),
    (r"(\d+) drops?", '{1} หยด'),
    (r"(\d+) results?", '{1} ผล'),
    (r"Tilt from: (.+)", 'มุมเอียงจาก: {1}'),
    (r"Scale: (.+)", 'สเกล: {1}'),
    (r"Rot: (.+)", 'หมุน: {1}'),
    (r"Rotation angle: (.+)", 'มุมหมุน: {1}'),
    (r"Fit: (.+)", 'วิธีฟิต: {1}'),
    (r"working … (.+)", 'กำลังทำงาน … {1}'),
    (r"(\d+) of (\d+) frames fitted", 'ฟิตได้ {1} จาก {2} เฟรม'),
    (r"every frame: (\d+) of (\d+) frames, s\.d\. (.+)", 'ทุกเฟรม: {1} จาก {2} เฟรม, s.d. {3}'),
    (r"mean of (\d+) drops?, s\.d\. (.+?), each at 75–95 % of its life", 'เฉลี่ย|จาก {1} หยด, s.d. {2} วัด|ที่ 75–95 % ของ|อายุ|แต่ละ|หยด'),
    (r"one drop, each at 75–95 % of its life", 'หยดเดียว วัดที่ 75–95 % ของอายุหยด'),
    (r"Only (\d+) frames? of each drop can be used: feed slower \(10 s per drop or more\) or record more frames per second\.",
     'ใช้|ได้|แค่ {1} เฟรม|ต่อ|หยด: ควร|หยด|ช้า|ลง (หยด|ละ 10 s ขึ้น|ไป) หรือ|บันทึก|เฟรม|ต่อ|วินาที|ให้|มาก|ขึ้น'),
    (r"Far from the other drops, but still in the mean: (.+)\. Look at it in the video\.",
     'ต่าง|จาก|หยด|อื่น|มาก แต่|ยัง|อยู่|ใน|ค่าเฉลี่ย: {1} ควร|เปิด|ดู|ใน|วิดีโอ'),
    (r"drop (\d+) \((.+?)\)", 'หยด|ที่ {1} ({2})'),
    (r"(\d+) drops could not be fitted and are not in the mean\.", 'ฟิต|ไม่|ได้ {1} หยด ไม่|อยู่|ใน|ค่าเฉลี่ย'),
    (r"left (\S+)    right (\S+)", 'ซ้าย {1}    ขวา {2}'),
    (r"θ over time: working … (.+)", 'θ ตามเวลา: กำลังทำงาน … {1}'),
    (r"θ over time: working …", 'θ ตามเวลา: กำลังทำงาน …'),
    (r"θ over time: (\d+) of (\d+) frames", 'θ ตามเวลา: {1} จาก {2} เฟรม'),
    (r"every drop", 'ทุกหยด'),
    (r"contact angle of every frame", 'มุมสัมผัสทุกเฟรม'),
    (r"tilt of every frame", 'มุมเอียงทุกเฟรม'),
    (r"no needle at the top of the box: crop again, with the needle in the box", 'ไม่|มี|เข็ม|ที่|ด้านบน|ของ|กรอบ: ครอป|ใหม่|ให้|ติด|เข็ม'),
    (r"too little needle above the drop: crop again, with the needle in the box", 'ติด|เข็ม|น้อย|เกินไป: ครอป|ใหม่|ให้|ติด|เข็ม|มากขึ้น'),
    (r"the box cuts the needle or the drop at the side: crop again, with the needle in the box", 'กรอบ|ตัด|เข็ม|หรือ|หยด|ที่|ด้าน|ข้าง: ครอป|ใหม่|ให้|กว้าง|ขึ้น'),
    (r"Fit failed: (.+)", 'ฟิตไม่สำเร็จ: {1}'),
    (r"Copy failed: (.+)", 'คัดลอกไม่สำเร็จ: {1}'),
    (r"No drop found: (.+)", 'ไม่พบหยด: {1}'),
    (r"No contact angle: (.+)", 'หามุมสัมผัสไม่ได้: {1}'),
    (r"Cannot detect the drop edge: (.+)", 'หาขอบหยดไม่ได้: {1}'),
    (r"Needle not found: (.+)", 'ไม่พบเข็ม: {1}'),
    (r"Row appended to (.+)", 'เพิ่มแถวลงใน {1} แล้ว'),
    (r"Remove the (\d+) results of this session from the table\?", 'ลบ|ผล|รอบ|นี้|ทั้ง {1} รายการ|ออกจาก|ตาราง|ไหม'),
    (r"drop shape analysis software  ·  version (.+)", 'ซอฟต์แวร์|วิเคราะห์|รูปทรง|หยด  ·  เวอร์ชัน {1}'),
    (r"Loading: (.+)", 'กำลังเปิด: {1}'),
    (r"Track with (.+?): (.+)", 'ติดตามด้วย {1}: {2}'),
    (r"Angles with (.+?): (.+)", 'หามุมด้วย {1}: {2}'),
    (r"(.+?)  ? ?Tilt from (.+?): (.+)", '{1}  มุมเอียงจาก {2}: {3}'),
    (r"analysing (.+?) \.\.\.", 'กำลังวิเคราะห์ {1} ...'),
    (r"(\d+) videos done", 'เสร็จ {1} วิดีโอ'),
    (r"batch finished: (\d+) drops fitted", 'Batch เสร็จ: ฟิตได้ {1} หยด'),
    (r"done in (.+?) s \((\d+) frames\)", 'เสร็จใน {1} s ({2} เฟรม)'),
    (r"Sliding angles of (\d+) videos", 'มุมไถลของ {1} วิดีโอ'),
    (r"Drops of (.+)", 'หยดของ {1}'),
    (r"γ against drop age · (\d+) drops", 'γ กับอายุหยด · {1} หยด'),
    (r"Sliding angle SA = (.+?)   \(frame (\d+), t = (.+?)\)", 'มุมไถล SA = {1}   (เฟรม {2}, t = {3})'),
    (r"brightness: SA (.+)", 'ความสว่าง: SA {1}'),
    (r"No angle found in (\d+) frames: .+", 'หา|มุม|ไม่|ได้|ใน {1} เฟรม: ตรวจ|กรอบ|ครอป (ตัวอย่าง|ต้อง|เป็น|สีเข้ม|ที่|ด้านล่าง) หรือ|ตั้ง B1, B2 ใน|หน้า|หลัก'),
    (r"(Young[-–]Laplace|Young[-–]Laplace L/R|Parabola|Polynomial|Robust|Conic L/R|Ellipse|Circle|Height-width): (.+)", '{1}: {2}'),
]]


_ICON = re.compile(r"^((?:[^\w(\[\u0370-\u03ff%°–]|_)*)(.*?)(\s*)$", re.S)
_CACHE = {}


def _known(core):
    t = TH.get(core)
    if t is not None:
        return t
    for rx, out in PATTERNS:
        m = rx.fullmatch(core)
        if m:
            return re.sub(r"\{(\d)\}", lambda k: tr(m.group(int(k.group(1)))), out)
    return None


def tr(text):
    """The text in the language chosen now; unknown texts come back as they are."""
    if LANG[0] != "TH" or not isinstance(text, str) or not text.strip():
        return text
    if text in _CACHE:
        return _CACHE[text]
    if "\n" in text and text.strip() not in TH:
        out = "\n".join(tr(p) for p in text.split("\n"))
    else:
        bare = text.strip()
        out = _known(bare)
        if out is not None:
            out = text.replace(bare, out, 1)
        else:
            icon, core, tail = _ICON.match(text).groups()
            out = _known(core)
            if out is None and " · " in core:                    # parts: "name of the plot · file"
                parts = core.split(" · ")
                new = [tr(p) for p in parts]
                out = " · ".join(new) if new != parts else None
            if out is None:                                      # "text 1.  text 2." (a method note with an addition)
                a, dot, b = core.partition(". Uses the crop of step 3.")
                if dot and a + "." in TH:
                    out = TH[a + "."] + " " + TH["Uses the crop of step 3."]
            out = text if out is None else icon + out + tail
    out = out.replace("|", "\u200b") if out != text else out
    if len(_CACHE) < 5000:
        _CACHE[text] = out
    return out


_THAI = re.compile("[\u0e01-\u0e5b]")
_FONT_CLASSES = (tk.Label, tk.Button, tk.Checkbutton, tk.Radiobutton, tk.LabelFrame, tk.Menubutton)


def _parts(w, font):
    """(family, size, style ...) of a font given as a tuple or as Tk text; None for a named font."""
    try:
        f = tuple(font) if isinstance(font, (tuple, list)) else tuple(w.tk.splitlist(str(font)))
        return (str(f[0]), int(f[1])) + tuple(str(x) for x in f[2:])
    except (tk.TclError, ValueError, IndexError):
        return None


def _thai_font(w, font):
    """The same size and weight in Noto Sans Thai Looped (fonts/): Lexend has no Thai letters, and what Windows puts
    in their place is small and uneven."""
    fam = th.thai_family()
    if not fam:
        return font
    p = _parts(w, font)
    if p:
        size, bold = p[1], "bold" in " ".join(p[2:]) or p[0].endswith("SemiBold")
    else:
        try:
            a = tkfont.Font(font=font).actual()
        except Exception:
            return font
        size, bold = a["size"], a["weight"] == "bold" or a["family"].endswith("SemiBold")
    return (fam + " SemiBold", size) if bold else (fam, size)


def _wrap(w, text, font, width):
    """Lines no wider than width, broken between Thai words (marked with U+200B) or at spaces."""
    def size(s):
        try:
            return int(w.tk.call("font", "measure", font, s.replace("\u200b", "")))
        except (tk.TclError, ValueError):
            return 0
    out = []
    for para in text.split("\n"):
        line = ""
        for bit in re.findall(r"[^ \u200b]*[ \u200b]*", para):
            if line.strip() and size((line + bit).rstrip()) > width:
                out.append(line.rstrip()); line = bit
            else:
                line += bit
        out.append(line)
    return "\n".join(out)


def _with_font(self, opts):
    """Thai text gets the Thai font and is wrapped here; English text gets the font the program asked for."""
    d = dict(zip(opts[::2], opts[1::2]))
    if isinstance(self, tk.Canvas) or not ("-text" in d or "-font" in d or "-wraplength" in d) or not isinstance(self, tk.Widget):
        return opts
    if "-font" in d:
        self._en_font, self._font_eff = d["-font"], th.EFF[0]
    if "-wraplength" in d:
        self._en_wrap = d["-wraplength"]
    base = getattr(self, "_en_font", None)
    if base is None and isinstance(self, _FONT_CLASSES):
        base = th.tkf()
    if not base:
        return opts
    thai = LANG[0] == "TH" and bool(_THAI.search(tr(getattr(self, "_en_text", "") or "")))
    if thai:
        d["-font"] = _thai_font(self, base)
        if type(self) is tk.Label and isinstance(self.master, th.LButton):
            d["-borderwidth"] = 0               # tall letters: leave room for the edge of the button
        try:
            width = int(float(getattr(self, "_en_wrap", 0) or 0))
        except (TypeError, ValueError, tk.TclError):
            width = 0
        if width > 20:
            d["-text"] = _wrap(self, tr(self._en_text), d["-font"], width)
    elif getattr(self, "_thai_on", False):
        d["-font"] = base
    self._thai_on = thai
    return [x for kv in d.items() for x in kv]


def install():
    """Put tr() between the program and Tk, once."""
    if getattr(tk.Misc, "_dropix_lang", False):
        return
    options, heading = tk.Misc._options, ttk.Treeview.heading

    def _options(self, cnf, kw=None):
        opts = list(options(self, cnf, kw))
        for i in range(0, len(opts) - 1, 2):
            k, v = opts[i], opts[i + 1]
            if k == "-text" and isinstance(v, str):
                if not isinstance(self, tk.Canvas):
                    self._en_text = v
                opts[i + 1] = tr(v)
            elif k in ("-label", "-message", "-detail", "-title") and isinstance(v, str):
                opts[i + 1] = tr(v)
        return tuple(_with_font(self, opts))

    def _heading(self, column, option=None, **kw):
        if isinstance(kw.get("text"), str):
            if not hasattr(self, "_en_head"):
                self._en_head = {}
            self._en_head[column] = kw["text"]
            kw["text"] = tr(kw["text"])
        return heading(self, column, option, **kw)

    tk.Misc._options = _options
    ttk.Treeview.heading = _heading
    tk.Misc._dropix_lang = True


def set_lang(lang, root=None):
    """EN or TH; with root: also every widget that is on the screen now."""
    LANG[0] = "TH" if lang == "TH" else "EN"
    _CACHE.clear()
    if root is not None:
        th.style_fonts(root, LANG[0] == "TH")
        _refresh(root)


def rescale(w):
    """After th.set_zoom(): the fonts of the plain tk widgets (CustomTkinter resizes its own)."""
    own = getattr(w, "_en_font", None)
    f = _parts(w, own) if own else None
    try:
        if f and f[1] > 0:                      # pixels (below 0) are CustomTkinter's
            size = max(7, int(round(f[1] * th.EFF[0] / getattr(w, "_font_eff", th.EFF[0]))))
            tk.Misc.configure(w, font=(f[0], size) + tuple(f[2:]))
        elif not own and isinstance(w, _FONT_CLASSES):
            tk.Misc.configure(w, font=th.tkf())
    except tk.TclError:
        pass
    for c in w.winfo_children():
        rescale(c)


def _refresh(w):
    try:
        t = getattr(w, "_en_text", None)
        if isinstance(t, str) and t.strip():
            tk.Misc.configure(w, text=t)
        if isinstance(w, ttk.Treeview):
            for c, t in list(getattr(w, "_en_head", {}).items()):
                w.heading(c, text=t)
    except tk.TclError:
        pass
    for c in w.winfo_children():
        _refresh(c)

# AIC Turku instrument database: open questions

For a Claude session reading the facility's storage. Answers go back into the
instrument records in `AIC-Turku/AIC-Turku-database` (`instruments/*.yaml`).

## How to report answers

- Give each answer with where it was found (file name and path, document type,
  date). Answers without a source can't be used.
- Report only what a document actually says. "Not found" is a useful answer;
  a guess is not.
- **Never copy into the answer:** serial numbers, PO or order numbers, prices,
  e-mail addresses, phone numbers or people's names. These records are public.
  Where a question depends on a serial number (one does, below), answer only
  the range asked for.
- Good places to look: quotes and order confirmations, delivery notes,
  installation and acceptance reports, service reports, filter-cube labels or
  photos, and software configuration exports (ZEN hardware configuration,
  NIS-Elements, LAS X, SlideBook, Imspector).

---

## By instrument

### 3i CSU-W1 Spinning Disk
1. **X-Cite XLED1:** which LED modules are fitted? Give each module's centre wavelength and bandwidth, or its module name.
2. **CSU-W filter turret:** what are the manufacturer and part number of the *VIS quad-band confocal dichroic*, the *NIR short-pass confocal dichroic* and the *NIR beam combiner*? Spectra or band edges also help.
3. **Emission filter wheel 2 (second camera):** what filters are in positions 1–5?
4. **Laser power QC 2016, 2017, 2018, 2019 and 2021:** the records lack the measured values. Is there an old QC spreadsheet with laser, setpoint, measured power, units and where the power was measured?
5. **Maintenance 2016–2025** (preventive visits 2016, 2017, 2018, 2019 and 2021; Z-drive repair 2025-04; LED module replacement 2025-09): for each visit, why was it done, and what state was the microscope left in? Service reports should say.

### 3i Marianas CSU-W1 Spinning Disk Med C
6. **CoolLED pE-300white:** is it the **SB** or the **MB** version? The order or the unit's label says.
7. **Zeiss VIS-LED** (transmitted light): any emission spectrum or colour temperature?
8. **CSU-W filter turret, position 1:** what dichroic is it (manufacturer and part number)?
9. **ASI motorized stage and ASI piezo Z stage:** which models?

### Abberior STED
10. **Imspector:** which version is installed?
11. **Confocal PMT:** which Hamamatsu model (for its peak QE)?
12. **CCD camera:** which manufacturer and model? It's recorded as "Generic monochrome CCD".
13. **Scanner:** does the galvo scanner have a named unit, or is it simply Abberior's?

### EVOS fl
14. **On-board EVOS software:** which version?
15. *(optional)* **LED light cubes:** does any document give the LED bandwidths? The filters are already recorded.

### Lambert FLIM
16. **Multi-LED excitation:** who made it, and what are the bandwidths of the 406, 469 and 533 nm LEDs? The Lambert quote or delivery notes may say.
17. **Acquisition software:** what is its name and version?
18. **LIFA camera:** which camera and intensifier is it (LI2CAM or TRiCAM; fibre- or lens-coupled; intensifier generation and photocathode)? Lambert gives an effective pixel size of 10.3 µm for fibre-coupled units and 12.9 µm lens-coupled; the QE depends on the photocathode.

### Leica DM IRBE, Leica DM RB, Leica DM RE
19. **Camera:** which camera is on each stand, by manufacturer and model, and what is its pixel size?

### Leica STELLARIS 8 FALCON FLIM
20. **LAS X:** which version is installed? This covers the STELLARIS Control Software, Dye Finder, Assay Editor, Live Data Mode and MicroLab.
21. **Scanner:** is the tandem scanner a named unit?

### Leica Thunder
22. **LAS X with Navigator:** which version?
23. **Filter cube CYR71010 (11525416):** what does the dichroic do above 750 nm? Leica's published curve stops there, so the Cy7 band above the 763 nm edge is not recorded. The other bands of both cubes are now recorded.
24. **Leica K3C colour camera:** what is its QE, if any document gives it?

### MSquared Aurora Airy Beam
25. **M Squared Cubes Acquisition:** which version?
26. **Hamamatsu ORCA-Flash4.0 V2 (C11440-22CU):** is the serial number **100001 or higher** (82% peak QE) or **9999 or lower** (72%)? Answer only "≥100001" or "≤9999".
27. **Scanner:** is the tandem scanner a named unit?

### Nikon Ti2-E Crest V3 Spinning Disk
28. **MXR00547 V3 DualCam GFP/mCherry 2-band Celesta set:** what are its parts, the image-splitting dichroic and the two emission filters, with part numbers or bands?
29. **D-LEDI:** what are the bandwidths of the 385, 475, 550 and 621 nm channels?
30. **Kinetix cameras:** which camera is on which port or channel? They are recorded as two identical "Kinetix".
31. **Neutral density filter:** confirm its transmission. The record has 5% only in a note.
32. **NIS-Elements AR:** which version?
33. **Scanner:** confirm the spinning-disk unit, e.g. CrestOptics X-Light V3.

### Nikon Ti2-E TIRF/FRAP
34. **Chroma TRF89901-EMv2 TIRF cube:** is the set's quad emitter ZET405/488/561/640mv2 mounted in the cube, or is it not fitted? The exciter's bands are now recorded from Chroma's spectrum.
    **Chroma 89006 set:** where are its exciters (ET430/24x, ET500/20x, ET572/35x) fitted, and are its emitters ET470/24m and ET632/60m installed anywhere? NIS-Elements lists only the dichroic for the cube and only the 535/30 emitter in the Em1 wheel.

### ONI Nanoimager
35. **Emission splitter:** is it the **560 nm** or the **640 nm** split dichroic?
36. **NimOS:** which version?

### Olympus BX60
37. **Olympus Cell^D:** which version?

### Optics11 Life Pavone
38. **Fluorescence module:** confirm the dichroic and emission filter by manufacturer and part number. The recorded 410/504/582/669 and 440/521/607/700 match Semrock FF410/504/582/669-Di01 and FF01-440/521/607/700, but no Optics11 document confirms it.
39. **Integrated monochrome CMOS camera:** what are its sensor model, pixel size and QE?

### Zeiss AxioZoom V16
40. **ZEN Pro:** which version?

### Zeiss LSM 880 with Airyscan
42. **Main beam splitters (MBS):** which are fitted? The ZEN hardware configuration lists them, e.g. MBS 488, MBS 488/561/633, MBS 405 invisible.

### Zeiss TIRF
43. **Acquisition software:** what is its name and version?
44. **Lasers at 488, 561 and 639 nm:** who made them?
45. **Hamamatsu ORCA-Flash4.0:** which generation, V1, V2 or V3, with its model number (C11440-…/C13440-…)?

### Agilent xCELLigence RTCA eSight
47. **Blue, green and red channels:** what is each channel's dichroic?
48. **Camera:** which sensor is in the 5 MP monochrome CMOS camera?

### Deltavision OMX
49. **Three PCO Edge cameras:** what are their port or channel names?

### Retired instruments (low priority)
50. **Zeiss LSM 510 JPK AFM:** what were the laser, PMT, objective, scanner and acquisition software?
51. **Leica TCS SP5 Multiphoton:** who made the non-descanned PMTs? Which version of LAS AF was installed?

---

## Decisions for you, not documents

- **Light-source roles:** 56 sources on 15 instruments have no recorded role (excitation, transmitted illumination, depletion…). Most are obvious, such as the EVOS cube LEDs, which are excitation. I can draft them all for you to confirm.
- **Stand orientation:** the MSquared Aurora and the ONI Nanoimager are recorded as "other". Is there a better term, or is "other" right?
- **Old 3i records:** the 2016–2021 maintenance and QC files use an older format. Should they be brought up to the current format, filling in only what documents support?

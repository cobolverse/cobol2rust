000100* Fixed-format tolerance (audit S02/S04/S05/S11): sequence numbers
000110* in columns 1-6, column-7 continuation joins, 'D' debug lines,
000120* '/' page-eject lines and '$' vendor directives are accepted.
000200 IDENTIFICATION DIVISION.
000205 PROGRAM-ID. CONTSEQ.
000210D    DISPLAY "this debug line is ignored".
000220/    page-eject comment ignored
000230$SET SOURCEFORMAT(FIXED)
000300 DATA DIVISION.
000400 WORKING-STORAGE SECTION.
000410 01 W-NAME PIC XX VALUE "XY".
000420 01 N PIC 9(3) VALUE 0.
000500 PROCEDURE DIVISION.
000510     DISPLAY "AA"
000520-        "BB".
000530     MOVE 7 TO W-
000540-NAME.
000550     DISPLAY N W-NAME.
000560     STOP RUN.

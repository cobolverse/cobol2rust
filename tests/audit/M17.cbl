       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 X PIC X(4).
       PROCEDURE DIVISION.
           MOVE ALL "AB" TO X.
           DISPLAY X.
           MOVE QUOTE TO X.
           DISPLAY X.
           IF X = ALL QUOTE DISPLAY "quotes".
           STOP RUN.

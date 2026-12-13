       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC 9 VALUE 3.
       PROCEDURE DIVISION.
           IF A = 1 OR 3 DISPLAY "one or three".
           IF A > 1 AND < 5 DISPLAY "between".
           STOP RUN.

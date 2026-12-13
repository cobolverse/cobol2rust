       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 IX USAGE INDEX.
       PROCEDURE DIVISION.
           SET IX TO 3.
           SET IX UP BY 1.
           IF IX = 4 DISPLAY "index 4".
           STOP RUN.

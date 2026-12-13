       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 S PIC X VALUE "A".
          88 S-ON VALUE "A" "B".
       PROCEDURE DIVISION.
           IF S-ON DISPLAY "on".
           SET S-ON TO TRUE.
           STOP RUN.

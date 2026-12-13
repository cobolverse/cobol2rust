       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 S PIC X(20) VALUE "A,,B  C".
       01 P1 PIC X(3).
       01 P2 PIC X(3).
       01 P3 PIC X(3).
       PROCEDURE DIVISION.
           UNSTRING S DELIMITED BY ALL "," OR ALL " "
               INTO P1 P2 P3.
           DISPLAY "[" P1 "][" P2 "][" P3 "]".
           STOP RUN.

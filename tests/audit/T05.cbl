       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 S PIC X(10) VALUE "AB;CDE".
       01 P1 PIC X(4).
       01 D1 PIC X.
       01 C1 PIC 9.
       PROCEDURE DIVISION.
           UNSTRING S DELIMITED BY ";"
               INTO P1 DELIMITER IN D1 COUNT IN C1.
           DISPLAY "[" P1 "][" D1 "][" C1 "]".
           STOP RUN.

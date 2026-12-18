       IDENTIFICATION DIVISION.
       PROGRAM-ID. STRNUM.
      * cobol2rust#5: a numeric sending item of STRING contributes its
      * storage bytes, not a formatted number.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 N        PIC 9(6) VALUE 21208.
       01 V        PIC 9(3)V99 VALUE 12.5.
       01 SN       PIC S9(4) VALUE -123.
       01 SP       PIC S9(4) VALUE 45.
       01 E        PIC ZZ9.99 VALUE 7.5.
       01 OUT-S    PIC X(20) VALUE SPACES.
       01 OUT-T    PIC X(30) VALUE SPACES.
       PROCEDURE DIVISION.
       MAIN-PARA.
           STRING "ACCT" DELIMITED BY SIZE
                  N DELIMITED BY SIZE
                  INTO OUT-S
           DISPLAY "[" OUT-S "]"
           STRING V "|" SN "|" SP "|" E DELIMITED BY SIZE INTO OUT-T
           DISPLAY "[" OUT-T "]"
           STOP RUN.

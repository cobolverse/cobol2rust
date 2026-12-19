       IDENTIFICATION DIVISION.
       PROGRAM-ID. STRPAD.
      * cobol2rust#7 (crustsmith seed 242): STRING writes only the
      * characters it transfers; the rest of the receiver keeps its
      * old contents (here the zeros from VALUE ZEROS).
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 R PIC X(12) VALUE ZEROS.
       01 A PIC X(6) VALUE "ITEM".
       01 S PIC X(10) VALUE "abcdefghij".
       PROCEDURE DIVISION.
           STRING A DELIMITED BY SIZE
                  "FIELD" DELIMITED BY SIZE
                  INTO R
           END-STRING
           DISPLAY R
           STRING "XY" DELIMITED BY SIZE INTO S
           DISPLAY "[" S "]"
           STOP RUN.

      * allhex.cbl -- VALUE ALL X".." repeats the characters the hex
      * digits name, not the digits themselves (cobol2rust#39); a plain
      * VALUE X".." gets the same decoding.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. ALLHEX.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 DASHES PIC X(5) VALUE ALL X"2D".
       01 AX      PIC X(3) VALUE ALL X"41".
       01 MX      PIC X(6) VALUE ALL X"2D2D".
       01 HV      PIC X(3) VALUE X"4A4B4C".
       PROCEDURE DIVISION.
           DISPLAY "[" DASHES "]"
           DISPLAY "[" AX "]"
           DISPLAY "[" MX "]"
           DISPLAY "[" HV "]"
           STOP RUN.

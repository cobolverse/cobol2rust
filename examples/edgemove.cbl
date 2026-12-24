       IDENTIFICATION DIVISION.
       PROGRAM-ID. EDGEMOVE.
      * cobol2rust#43: a numeric-edited sending item must contribute its
      * edited image ("         5", not "5") to a PIC X receiver, and
      * DISPLAY of the edited item itself must keep working.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 E PIC ZZZZZZZZZZ9 VALUE 5.
       01 X PIC X(11).
       01 Y PIC X(20).
       01 N PIC 9(5) VALUE 12345.
       PROCEDURE DIVISION.
           MOVE E TO X
           DISPLAY "[" X "]"
           MOVE E TO Y
           DISPLAY "[" Y "]"
           DISPLAY "[" E "]"
           MOVE N TO E
           DISPLAY "[" E "]"
           IF X = "          5"
               DISPLAY "edited-match"
           ELSE
               DISPLAY "edited-nomatch"
           END-IF
           STOP RUN.

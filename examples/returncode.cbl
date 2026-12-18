       IDENTIFICATION DIVISION.
       PROGRAM-ID. RETCODE.
      * cobol2rust#10: RETURN-CODE is a special register; its value
      * when the run ends is the program's exit status.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 N PIC 9 VALUE 2.
       PROCEDURE DIVISION.
           ADD N TO RETURN-CODE
           IF RETURN-CODE = 2
               DISPLAY "RC TWO"
           END-IF
           MOVE 3 TO RETURN-CODE
           DISPLAY "DONE"
           STOP RUN.

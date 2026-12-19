       IDENTIFICATION DIVISION.
       PROGRAM-ID. WHENS.
      * cobol2rust#5: stacked WHENs share the statements that follow
      * them: WHEN 1 WHEN 2 stmt means "1 or 2 -> stmt".
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 K        PIC 9 VALUE 0.
       01 HITS     PIC 9 VALUE 0.
       01 OTHERS   PIC 9 VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           PERFORM VARYING K FROM 1 BY 1 UNTIL K > 4
               EVALUATE K
                   WHEN 1
                   WHEN 2
                   WHEN 3
                       ADD 1 TO HITS
                   WHEN OTHER
                       ADD 1 TO OTHERS
               END-EVALUATE
           END-PERFORM
           DISPLAY "HITS " HITS " OTHERS " OTHERS
           STOP RUN.

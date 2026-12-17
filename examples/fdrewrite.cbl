      * FD clauses + REWRITE ... FROM (audit F21/F17): the informational
      * FD clauses real programs carry are accepted, and REWRITE can
      * replace the record from a field.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. FDREWRITE.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT OUT-F ASSIGN TO "fdrewrite.dat".
       DATA DIVISION.
       FILE SECTION.
       FD OUT-F
           BLOCK CONTAINS 0 RECORDS
           RECORD CONTAINS 5 CHARACTERS
           LABEL RECORDS ARE STANDARD
           VALUE OF FILE-ID IS "fdrewrite.dat".
       01 REC PIC X(5).
       WORKING-STORAGE SECTION.
       01 WS PIC X(5) VALUE "WORLD".
       PROCEDURE DIVISION.
           OPEN OUTPUT OUT-F.
           MOVE "HELLO" TO REC.
           WRITE REC.
           CLOSE OUT-F.
           OPEN I-O OUT-F.
           READ OUT-F INTO REC.
           REWRITE REC FROM WS.
           CLOSE OUT-F.
           OPEN INPUT OUT-F.
           READ OUT-F INTO REC AT END DISPLAY "end"
               NOT AT END DISPLAY REC.
           CLOSE OUT-F.
           STOP RUN.

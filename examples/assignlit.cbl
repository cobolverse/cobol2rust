       IDENTIFICATION DIVISION.
       PROGRAM-ID. ASSIGNLIT.
      * SELECT ... ASSIGN TO "literal" names the file (cobol2rust#33)
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT WORK-FILE ASSIGN TO "build/assignlit.dat"
               ORGANIZATION IS LINE SEQUENTIAL.
           SELECT READ-FILE ASSIGN TO "build/assignlit.dat"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD WORK-FILE.
       01 WREC PIC X(20).
       FD READ-FILE.
       01 RREC PIC X(20).
       WORKING-STORAGE SECTION.
       01 N PIC 99 VALUE 0.
       PROCEDURE DIVISION.
           OPEN OUTPUT WORK-FILE.
           MOVE "alpha" TO WREC.
           WRITE WREC.
           MOVE "beta" TO WREC.
           WRITE WREC.
           CLOSE WORK-FILE.
           OPEN INPUT READ-FILE.
           MOVE 0 TO N.
       LOOP.
           READ READ-FILE INTO RREC
               AT END
                   GO TO DONE
           END-READ
           ADD 1 TO N.
           GO TO LOOP.
       DONE.
           DISPLAY N.
           STOP RUN.

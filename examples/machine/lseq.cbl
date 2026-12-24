      * machine backend: ORGANIZATION LINE SEQUENTIAL reads
      * (cobol2rust#37).  lseq.dat holds the lines "AB", "CDEFG" and the
      * 7-byte "HIJKLMN": a whole line reads 00, the chunks of a long
      * line read 06 until the last (space-padded) chunk reads 00, then
      * AT END with status 10.  The quoted ASSIGN TO exercises the
      * machine backend's side of cobol2rust#33 (noted in #37).
       IDENTIFICATION DIVISION.
       PROGRAM-ID. LSEQ.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT F ASSIGN TO "lseq.dat" ORGANIZATION LINE SEQUENTIAL
               FILE STATUS IS FS.
       DATA DIVISION.
       FILE SECTION.
       FD F.
       01 R PIC X(5).
       WORKING-STORAGE SECTION.
       01 FS PIC XX.
       PROCEDURE DIVISION.
           OPEN INPUT F
           DISPLAY "OPEN " FS
           PERFORM UNTIL FS = "10"
               READ F
                   AT END
                       DISPLAY "AT END"
               END-READ
               DISPLAY "|" R "|" FS
           END-PERFORM
           CLOSE F
           STOP RUN.

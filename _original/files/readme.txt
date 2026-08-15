
                       -------------------------------
     
                          RIPtel Visual Telnet (tm)
          
                                 Version 3.1

                           (Driver version 3.0.7)

                       -------------------------------


            Copyright (c) 1996-97  TeleGrafix Communications, Inc.
                             All Rights Reserved


1.0 - INTRODUCTION
------------------

Thank you for purchasing RIPtel Visual Telnet(tm), a unique Internet software
program that allows you to experience graphics and multimedia over Telnet
connections.  RIPtel uses the third generation of TeleGrafix's Remote
Imaging Protocol(tm) scripting language (RIPscrip(tm)) online multimedia
technology.  RIPscrip allows the rapid transmission and display of graphics
and multimedia over any type of computing platform or telecommunications
link. 

RIPtel is commercial software.  Pursuant to the licensing agreement, you
may use this software for evaluation purposes only for 60 days without
charge.  After the expiration of the evaluation period, purchase of a
registered license is required.  Commercial distribution or use of RIPtel
requires a licensing agreement with TeleGrafix Communications, Inc.


2.0 - CHANGES IN THIS EDITION
-----------------------------

 - A sophisticated toolbench has been added to RIPtel's Tools menu.
   This allows you to define your own custom tools that may be launched
   at the touch of a key, or when particular files are downloaded.  See
   the toolbench help screens for all the fun details.

 - A new, highly requested feature has been added to the Setup screen.
   You can now change the default font used for the terminal emulation
   text window.  You have five choices to choose from.

 - Better support for color palettes.  Less "screen flickering" upon 
   startup of the software, and better desktop colors under Windows 95
   and NT 4.0.

 - Enhanced RIPscrip driver, now allows polygon-type objects to have
   4096 vertices.

 - Support for 32-bit TrueColor mode is now present.  For those of you
   out there who are using Microsoft Windows in 32-bit color mode,
   RIPtel will now properly work for you.

 - Fixed a minor problem when Telnetting to some sites.  For some
   UNIX systems, handling of the ENTER key was not correct, but would 
   cause an effect that appeared like the ENTER key was being pressed
   twice.  This had to do with BINARY mode telnet sessions, under some
   unusual circumstances.

 - Fixed a problem with the ANSI sequence "where is the cursor".  If you
   tried to place the cursor at some large location like (999,999) then
   query the cursor's position, you'd get back (1,1) instead.  This made
   auto-detecting the size of the text display area not possible.  This
   now works.

 - Fixed a problem with the $RESET(PAL)$ command.  This command wasn't
   activating the newly reset palette.


3.0 - DOCUMENTATION
-------------------
RIPtel has extensive documentation in its help system.  Simply click on
the RIPtel Help icon for detailed information.


4.0 - REPORTING BUGS
--------------------
If you discover any bugs in this software you can report them to TeleGrafix 
via Email at:

                       rip.support@telegrafix.com

Please be sure to report the exact version of RIPtel you're using, what
edition of Microsoft Windows you are running under, the type of computer
you are using (including video hardware), and any other information.
The more information we have, the easier it is to pinpoint a bug.


5.0 - KNOWN PROBLEMS
--------------------
   - When working with the outline font system, you may notice pixel
     anomalies with characters rotated 90ø or 270ø when bolding is enabled.
     This is a problem with our scalable font system and is currently
     being worked on by the vendor.  The only workaround is to use one of
     the Expanded or Wide variations of the fonts.  This situation is most
     notable at high point sizes.  At lower point sizes, the pixel glitches
     in the font are typically too small to be noticed.

   - Diamond Stealth Pro users under Windows 3.1 in 16-bit (32/64K) or 
     24-bit (16.7M) color modes may notice that transparent images don't
     work right.  You will notice this if you get frequent error messages
     about not being able to "get mask bitmap bits".  This is a bug in
     the Diamond Stealth Pro's Windows drivers.  Contact Diamond for new
     drivers.

   - When you have a Web browser configured under Windows 3.1, and that
     web browser is Netscape, RIPtel will fail to load Netscape if 
     Netscape is already loaded.  This works perfectly under Windows 95
     and NT.  This appears to be a Netscape limitation.  Further research
     will continue on this subject.

   - JPEG images do not display while they're downloading.

   - The macro Ctrl-Alt-F1 invokes the help system from inside the
     keystroke macro editor.

   - Drawing graphics over color 7 in the write mode "AND" does things 
     you wouldn't expect in AND mode.  We think this is a Windows 
     anomoly.


6.0 - UPDATES AND NEW EDITIONS
------------------------------
TeleGrafix periodically will be releasing upgrades and fixes to this 
software.  You may always get the latest patches to upgrade your software 
from the following Internet sites:

           FTP: ftp.telegrafix.com/pub/patches
           WWW: www.telegrafix.com/products/riptel


7.0 - ACKNOWLEDGEMENTS
----------------------
TeleGrafix is grateful for the help and support of our beta testers and
those customers who purchased the pre-release version of RIPtel Visual
Telnet. The reports sent in by these customers have been essential to
refining RIPtel to be a stable and useful Internet tool.  We especially
note the contribution of Mr. Jim Edwards (Route 66 Online of Houston, TX),
whose insights and observations were always helpful.

Special thanks are due to Mr. Alan McNamee of Advanced Systems Research in
West Linn, OR and his wife, Cindy.  Alan's diligent (and sometimes
aggravatingly dedicated) pursuit of bug hunting in RIPtel has helped us
create a remarkably solid product.  Alan has spent thousands of hours
testing RIPtel over the past 18 months, and his technical observations have
been right on the mark. Without Alan's single- minded dedication to the
task of locating bugs in the RIPscrip driver (and RIPtel itself), this
product would have taken far longer to produce.  His detective work and
creativity have demonstrated amply why Alan must be considered one of the
premier software engineers in the world today.  His efforts to help develop
this technology have carried an enormous personal cost to him, both
financially and in time away from his family. The personal sacrifice
endured by Alan and Cindy has been far beyond the call of duty.  Thank you
Alan, for a spectacular job!  And thank you, Cindy, for your constant
support and toleration of the craziness this project has brought into your
family life! 

One final special note. This software is officially dedicated to Mr. Bill
Pommenville of Cumberland, Rhode Island, and his charming wife, Margaret. 
Bill operated "RIPnet", the Fidonet newsgroup covering our technology, for
many years. Though Bill was never affiliated with TeleGrafix, we came to 
revere him as an unofficial goodwill ambassador for RIPscrip. Through his
actions, thousands of people learned about our technology and we received
much valuable feedback. Because of his unique vantage point, Bill was never
afraid to tell us what we needed to know -- not necessarily what we wanted
to hear.  We think that is the mark of a true friend.  Much of his advice
and insight is reflected in the product your are now using.  Last year,
Bill and Margaret experienced serious health setbacks and they were forced
to curtail some activities.  RIPnet was among them.  Bill, thanks for your
wonderful advice and friendship over the years - you are truly one of a
kind. Margaret, thanks for your gracious hospitality and support of 
RIPnet.  You are special people and we wish you the very best.


8.0 - CRAFTED ON CYBERSTREET
----------------------------
RIPtel and other TeleGrafix software products are coded and crafted on
CyberStreet, the nation's first official Internet technology zone, in
Winchester, Virgina.  TeleGrafix encourages other software developers to
locate their businesses on CyberStreet to qualify for tax and financial
incentives now available here.  Winchester is located near Washington, DC in
Virginia's Blue Ridge Mountain country and offers an exceptional quality of
life, and outstanding telecommunications connections.

For more information about CyberStreet, see our Web site at:

                      http://www.telegrafix.com/cyber


9.0 - CONTACT INFORMATION
-------------------------
TeleGrafix may be reached at the following locations:

                      TeleGrafix Communications, Inc.
                          111 Weems Lane, Suite 308
                          Winchester, VA 22601-3600
                          United States of America

         Voice: (540) 678-4050      WWW: http://www.telegrafix.com
         Sales: (540) 678-4051      FTP: ftp.telegrafix.com
           Fax: (540) 678-4052   Telnet: telnet.telegrafix.com
           BBS: (540) 678-4053    Email: info@telegrafix.com



'use client';

import React, { useEffect, useRef, useState } from 'react';
import Image from 'next/image';
import { useRouter } from 'next/navigation';
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  CheckCircle2,
  FileText,
  Layers,
  Loader2,
  Mic,
  Scale,
  Send,
  Shield,
  Volume2,
} from 'lucide-react';
import { useAppStore } from '@/lib/store';
import { toast } from 'sonner';
import { submitContactMessage, type ContactSubject } from '@/services/http/contact';
import { ApiRequestError } from '@/services/http/client';

const CONTACT_SUBJECTS: { value: ContactSubject; label: string }[] = [
  { value: 'general_enquiry', label: 'General enquiry' },
  { value: 'technical_support', label: 'Technical support' },
  { value: 'subscription_enquiry', label: 'Subscription enquiry' },
  { value: 'academic_institutional', label: 'Academic or institutional enquiry' },
  { value: 'feedback', label: 'Feedback' },
  { value: 'other', label: 'Other' },
];

const MESSAGE_MAX = 4000;

function useScrollReveal() {
  useEffect(() => {
    const nodes = Array.from(document.querySelectorAll('.cy-reveal'));
    if (!nodes.length) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      nodes.forEach((node) => node.classList.add('is-visible'));
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        }
      }),
      { threshold: 0.12, rootMargin: '0px 0px -8% 0px' },
    );
    nodes.forEach((node) => observer.observe(node));
    return () => observer.disconnect();
  }, []);
}

export default function HomePage() {
  const router = useRouter();
  const { loginAsGuest } = useAppStore();
  useScrollReveal();

  const [contactName, setContactName] = useState('');
  const [contactEmail, setContactEmail] = useState('');
  const [contactSubject, setContactSubject] = useState<ContactSubject>('general_enquiry');
  const [contactMessage, setContactMessage] = useState('');
  const [isSubmittingContact, setIsSubmittingContact] = useState(false);
  const [contactErrors, setContactErrors] = useState<Record<string, string>>({});
  const [contactSucceeded, setContactSucceeded] = useState(false);
  const submitGuard = useRef(false);

  const handleTryCourtly = () => {
    loginAsGuest();
    router.push('/dashboard');
  };

  const handleContactSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (submitGuard.current || isSubmittingContact) return;

    const name = contactName.trim();
    const email = contactEmail.trim();
    const message = contactMessage.trim();
    const errors: Record<string, string> = {};
    if (name.length < 2) errors.name = 'Please enter your full name.';
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) errors.email = 'Please enter a valid email address.';
    if (message.length < 10) errors.message = 'Please enter at least 10 characters.';
    if (message.length > MESSAGE_MAX) errors.message = `Please keep your message under ${MESSAGE_MAX} characters.`;
    setContactErrors(errors);
    if (Object.keys(errors).length) return;

    submitGuard.current = true;
    setIsSubmittingContact(true);
    try {
      await submitContactMessage({ name, email, subject: contactSubject, message });
      setContactSucceeded(true);
      setContactName('');
      setContactEmail('');
      setContactSubject('general_enquiry');
      setContactMessage('');
      setContactErrors({});
      toast.success('Your message has been received. Thank you for reaching out.');
    } catch (error: unknown) {
      const tooMany = error instanceof ApiRequestError && error.status === 429;
      toast.error(
        tooMany
          ? 'Too many messages from this network. Please try again later.'
          : 'We could not send your message right now. Please try again.',
      );
    } finally {
      setIsSubmittingContact(false);
      submitGuard.current = false;
    }
  };

  return (
    <main className="marketing-page font-ui">
      <section id="home" className="marketing-section marketing-hero scroll-mt-12">
        <Image
          src="/assets/marketing/courtly-hero-architecture.png"
          alt=""
          width={1672}
          height={941}
          priority
          sizes="100vw"
          className="marketing-hero-image"
        />
        <div className="marketing-shell marketing-hero-inner">
          <span className="marketing-hero-pill"><i aria-hidden="true" />AI-Powered Virtual Legal Practice Environment</span>
          <h1 className="font-editorial marketing-hero-title">Practice law before you<br />practice law.</h1>
          <p>
            Courtly is a virtual legal practice environment where students can experience
            realistic courtroom proceedings, develop advocacy skills, and track their progress
            through interactive simulations.
          </p>
          <div className="marketing-hero-actions">
            <button type="button" onClick={handleTryCourtly} className="marketing-primary-button">
              Try Courtly
              <ArrowRight aria-hidden="true" className="marketing-button-arrow" />
            </button>
            <a href="#about" className="marketing-secondary-button">
              Learn More
            </a>
          </div>
          <div className="marketing-hero-subnote">
            No credit card or registration required to <span>start practicing.</span>
          </div>
        </div>
      </section>

      <section id="about" className="marketing-section marketing-about scroll-mt-12">
        <div className="marketing-shell marketing-about-layout">
          <header className="marketing-about-heading">
            <span className="marketing-eyebrow">About Courtly</span>
            <h2 className="font-editorial">A better way to prepare for legal<br />practice.</h2>
          </header>

          <div className="marketing-about-columns">
            <div className="marketing-about-copy">
              <p>
                Law school teaches students how to think like lawyers, analyze statutes, and draft
                legal briefs. Yet aspiring advocates rarely have the opportunity to stand on their
                feet and practice oral submissions, witness examinations, and courtroom objections
                before entering actual practice.
              </p>
              <p>
                Courtly bridges the gap between academic theory and courtroom reality. It provides
                a safe, realistic virtual practice environment where students can test arguments,
                refine examination techniques, and learn courtroom procedure through repeated
                practice.
              </p>
            </div>
            <div className="marketing-about-copy">
              <p>
                Courtly uses fictional case exercises to help students practice issue spotting,
                evidence handling, and oral advocacy. It does not treat a legal proposition as
                authoritative unless a suitable verified source is supplied.
              </p>
              <p>
                Whether you are preparing for your first moot court competition, bar vocational
                assessment, or pupillage interview, Courtly gives you the confidence and experience
                to advocate effectively.
              </p>
            </div>
          </div>

          <div className="marketing-about-features">
            <article className="marketing-about-feature">
              <span className="marketing-about-feature-icon"><Scale aria-hidden="true" /></span>
              <h3>Procedural Authenticity</h3>
              <p>A Pakistan-focused Business and Commercial Law learning product, with source jurisdiction shown wherever comparative legal materials are displayed.</p>
            </article>
            <article className="marketing-about-feature">
              <span className="marketing-about-feature-icon"><Volume2 aria-hidden="true" /></span>
              <h3>Voice &amp; Speech Advocacy</h3>
              <p>Practice through spoken argument with virtual judges and witnesses, with full text fallback support.</p>
            </article>
            <article className="marketing-about-feature">
              <span className="marketing-about-feature-icon"><BarChart3 aria-hidden="true" /></span>
              <h3>Objective Judicial Scoring</h3>
              <p>Immediate rubric-grounded evaluations detailing advocacy strengths, legal accuracy, and areas for improvement.</p>
            </article>
          </div>
        </div>
      </section>

      <section className="marketing-section marketing-capabilities">
        <div className="marketing-shell marketing-capabilities-layout">
          <header className="marketing-capabilities-heading">
            <span className="marketing-eyebrow">Platform capabilities</span>
            <h2 className="font-editorial">Comprehensive tools for advocacy<br />development</h2>
            <p>Everything required to prepare, practice, and evaluate legal advocacy in one intuitive platform.</p>
          </header>

          <div className="marketing-capabilities-grid">
            <article className="marketing-capability-card">
              <span className="marketing-capability-icon"><Mic aria-hidden="true" /></span>
              <h3>Virtual Courtroom</h3>
              <p>Enter realistic proceedings with interactive virtual judges, opposing counsel, and witnesses. Present opening statements, examine witnesses, tender exhibits, and respond to objections under live procedural rules.</p>
            </article>
            <article className="marketing-capability-card">
              <span className="marketing-capability-icon"><BookOpen aria-hidden="true" /></span>
              <h3>Legal Workspace</h3>
              <p>Access statutory texts, foundational judicial precedents, and case law with pinpoint citations. Prepare argument outlines, organize notes, and conduct source-grounded legal research.</p>
            </article>
            <article className="marketing-capability-card">
              <span className="marketing-capability-icon"><BarChart3 aria-hidden="true" /></span>
              <h3>Performance Tracking</h3>
              <p>Evaluate session outcomes with multi-competency rubric analytics. Review detailed judicial feedback on legal analysis, etiquette, evidence handling, objection timing, and vocal delivery.</p>
            </article>
            <article className="marketing-capability-card">
              <span className="marketing-capability-icon"><Layers aria-hidden="true" /></span>
              <h3>Progressive Learning Levels</h3>
              <p>Advance through five structured tiers of advocacy proficiency. Build core procedural skills at lower levels before tackling high-pressure multi-issue trials.</p>
            </article>
            <article className="marketing-capability-card">
              <span className="marketing-capability-icon"><FileText aria-hidden="true" /></span>
              <h3>Case Preparation</h3>
              <p>Review complete case files containing undisputed facts, witness statements, contractual exhibits, and disputed legal issues before stepping up to the podium.</p>
            </article>
            <article className="marketing-capability-card">
              <span className="marketing-capability-icon"><Shield aria-hidden="true" /></span>
              <h3>Focused Practice Modes</h3>
              <p>Target specific skills with dedicated modules for witness cross-examination drills, rapid-fire objection practice, opening submissions, and judicial dialogue.</p>
            </article>
          </div>
        </div>
      </section>

      <section id="contact" className="marketing-section marketing-contact scroll-mt-12">
        <div className="marketing-contact-layout">
          <header className="marketing-contact-heading">
            <span className="marketing-eyebrow">Get in touch</span>
            <h2 className="font-editorial">Contact Us</h2>
            <p>Have questions about Courtly for your law school or academic cohort? Send us a message.</p>
          </header>
          <div className="marketing-contact-form-wrap">
            {contactSucceeded ? (
              <div role="status" className="marketing-success">
                <CheckCircle2 aria-hidden="true" />
                <div>
                  <h3 className="font-editorial">Message received</h3>
                  <p>Thank you for reaching out. Our team will review your message.</p>
                  <button type="button" onClick={() => setContactSucceeded(false)}>
                    Send another message
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleContactSubmit} noValidate className="marketing-contact-form marketing-contact-card">
                <div className="marketing-contact-form-row">
                  <div className="marketing-field">
                    <label htmlFor="contact-name">Your Name <span aria-hidden="true">*</span></label>
                    <input
                      id="contact-name"
                      type="text"
                      autoComplete="name"
                      placeholder="e.g. Professor Sarah Jenkins"
                      value={contactName}
                      onChange={(event) => setContactName(event.target.value)}
                      aria-invalid={Boolean(contactErrors.name)}
                      aria-describedby={contactErrors.name ? 'contact-name-error' : undefined}
                    />
                    {contactErrors.name && <p id="contact-name-error" className="marketing-field-error">{contactErrors.name}</p>}
                  </div>
                  <div className="marketing-field">
                    <label htmlFor="contact-email">Email Address <span aria-hidden="true">*</span></label>
                    <input
                      id="contact-email"
                      type="email"
                      autoComplete="email"
                      placeholder="name@university.edu"
                      value={contactEmail}
                      onChange={(event) => setContactEmail(event.target.value)}
                      aria-invalid={Boolean(contactErrors.email)}
                      aria-describedby={contactErrors.email ? 'contact-email-error' : undefined}
                    />
                    {contactErrors.email && <p id="contact-email-error" className="marketing-field-error">{contactErrors.email}</p>}
                  </div>
                </div>
                <div className="marketing-field">
                  <label htmlFor="contact-subject">Subject</label>
                  <select
                    id="contact-subject"
                    className="cy-select"
                    value={contactSubject}
                    onChange={(event) => setContactSubject(event.target.value as ContactSubject)}
                  >
                    {CONTACT_SUBJECTS.map((subject) => (
                      <option key={subject.value} value={subject.value}>{subject.label}</option>
                    ))}
                  </select>
                </div>
                <div className="marketing-field">
                  <label htmlFor="contact-message">Message</label>
                  <textarea
                    id="contact-message"
                    rows={2}
                    maxLength={MESSAGE_MAX}
                    placeholder="Tell us about your requirements, cohort size, or specific inquiries…"
                    value={contactMessage}
                    onChange={(event) => setContactMessage(event.target.value)}
                    aria-invalid={Boolean(contactErrors.message)}
                    aria-describedby={contactErrors.message ? 'contact-message-error' : undefined}
                  />
                  {contactErrors.message && <p id="contact-message-error" className="marketing-field-error">{contactErrors.message}</p>}
                </div>
                <button type="submit" disabled={isSubmittingContact} className="marketing-primary-button">
                  {isSubmittingContact ? <Loader2 aria-hidden="true" /> : <Send aria-hidden="true" />}
                  {isSubmittingContact ? 'Sending…' : 'Send Message'}
                </button>
              </form>
            )}
          </div>
        </div>
      </section>
    </main>
  );
}
